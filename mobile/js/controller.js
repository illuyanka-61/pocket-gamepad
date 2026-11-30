/**
 * ============================================================================
 * PocketGamepad — Controller State Manager & Network Transmitter
 * Milestone 4: Controller Input Processing
 * ============================================================================
 * 
 * This file manages the canonical internal controller state, updates the local
 * diagnostic debug panel, and transmits controller state changes over the
 * WebSocket connection when connected.
 * 
 * Key concepts for beginners:
 * - State Snapshot: Every packet contains the complete state of all buttons,
 *   sticks, and triggers. Even if one event were somehow missed, the very next
 *   packet corrects the desktop receiver's entire view.
 * - Change Detection + Analog Throttling: Touchscreens fire pointermove events
 *   60–120+ times per second. Sending identical values wastes Wi-Fi bandwidth,
 *   so we skip duplicates, throttle continuous analog drags (~16ms / 60Hz),
 *   and always send button presses and releases IMMEDIATELY.
 */

'use strict';

/**
 * ControllerStateManager
 * Encapsulates the controller's current state, debug UI updates, and transmission scheduling.
 */
class ControllerStateManager {
  constructor(connectionProvider = null) {
    // Canonical state model matching docs/TECHNICAL_ARCHITECTURE.md
    this.state = {
      buttons: {
        a: false,
        b: false,
        x: false,
        y: false,
        lb: false,
        rb: false,
        start: false,
        back: false,
        guide: false,
        dpad_up: false,
        dpad_down: false,
        dpad_left: false,
        dpad_right: false
      },
      sticks: {
        left: { x: 0.0, y: 0.0 },
        right: { x: 0.0, y: 0.0 }
      },
      triggers: {
        lt: 0.0,
        rt: 0.0
      }
    };

    // Set of currently active pointer IDs touching the screen
    this.activePointers = new Set();

    // Connection reference (injectable for automated tests; defaults to window.pocketConnection)
    this.connectionProvider = connectionProvider;

    // Network transmission throttling & deduplication state
    this.analogThrottleMs = 16; // ~60 Hz ceiling for continuous analog motion
    this.lastTransmitTime = 0;
    this.pendingAnalogTimer = null;
    this.lastSentSnapshotKey = null;

    // Cache DOM elements for fast debug updates (when running in browser)
    const hasDom = typeof document !== 'undefined';
    this.debugElements = hasDom ? {
      panel: document.getElementById('debug-panel'),
      toggleBtn: document.getElementById('btn-debug-toggle'),
      pointerCount: document.getElementById('debug-pointer-count'),
      lsVal: document.getElementById('debug-ls'),
      rsVal: document.getElementById('debug-rs'),
      triggersVal: document.getElementById('debug-triggers'),
      buttonsList: document.getElementById('debug-buttons')
    } : {};

    // Flag for debug panel visibility
    this.isDebugVisible = false;

    // Throttle debug UI rendering using requestAnimationFrame
    this.needsRender = true;
    if (hasDom) {
      this.initDebugUI();
    }
    if (typeof requestAnimationFrame !== 'undefined') {
      this.startRenderLoop();
    }
  }

  /**
   * Resolves the active connection manager (injected or browser global).
   */
  getConnection() {
    if (this.connectionProvider) {
      return this.connectionProvider;
    }
    if (typeof window !== 'undefined' && window.pocketConnection) {
      return window.pocketConnection;
    }
    return null;
  }

  /**
   * Updates a digital button state.
   * Digital transitions are always scheduled for immediate network transmission.
   * @param {string} buttonName - Identifier (e.g. 'a', 'b', 'lb', 'dpad_up')
   * @param {boolean} isPressed - true if pressed, false if released
   */
  setButtonState(buttonName, isPressed) {
    if (Object.prototype.hasOwnProperty.call(this.state.buttons, buttonName)) {
      const normalized = Boolean(isPressed);
      if (this.state.buttons[buttonName] !== normalized) {
        this.state.buttons[buttonName] = normalized;
        this.needsRender = true;
        this.scheduleTransmission(true); // Immediate for crisp button response
      }
    }
  }

  /**
   * Updates an analog stick's coordinates.
   * Values are clamped strictly to [-1.0, 1.0].
   * Negative Y is UP, positive Y is DOWN.
   * @param {'left' | 'right'} stickName
   * @param {number} x
   * @param {number} y
   */
  setStickState(stickName, x, y) {
    if (!this.state.sticks[stickName]) return;

    const safeX = Number.isFinite(x) ? x : 0.0;
    const safeY = Number.isFinite(y) ? y : 0.0;

    // Math.min/Math.max clamping ensures numbers stay strictly within [-1.0, 1.0]
    const clampedX = Math.max(-1.0, Math.min(1.0, safeX));
    const clampedY = Math.max(-1.0, Math.min(1.0, safeY));

    const roundedX = Number(clampedX.toFixed(3));
    const roundedY = Number(clampedY.toFixed(3));
    const cleanX = roundedX === 0 ? 0 : roundedX;
    const cleanY = roundedY === 0 ? 0 : roundedY;

    const current = this.state.sticks[stickName];
    if (current.x === cleanX && current.y === cleanY) {
      return; // Skip duplicate coordinate updates
    }

    current.x = cleanX;
    current.y = cleanY;
    this.needsRender = true;

    // Returning a stick to center (0, 0) sends immediately so releases are never delayed
    const isCenterRelease = (cleanX === 0 && cleanY === 0);
    this.scheduleTransmission(isCenterRelease);
  }

  /**
   * Updates an analog trigger's value.
   * Values are clamped strictly to [0.0, 1.0].
   * @param {'lt' | 'rt'} triggerName
   * @param {number} value
   */
  setTriggerState(triggerName, value) {
    if (!Object.prototype.hasOwnProperty.call(this.state.triggers, triggerName)) return;

    const safeVal = Number.isFinite(value) ? value : 0.0;
    const clampedVal = Math.max(0.0, Math.min(1.0, safeVal));
    const roundedVal = Number(clampedVal.toFixed(3));
    const cleanVal = roundedVal === 0 ? 0 : roundedVal;

    if (this.state.triggers[triggerName] === cleanVal) {
      return; // Skip redundant updates
    }

    this.state.triggers[triggerName] = cleanVal;
    this.needsRender = true;

    // Releasing trigger to 0.0 sends immediately
    this.scheduleTransmission(cleanVal === 0);
  }

  /**
   * Registers a pointer contact.
   * @param {number} pointerId
   */
  registerPointer(pointerId) {
    this.activePointers.add(pointerId);
    this.needsRender = true;
  }

  /**
   * Unregisters a pointer contact.
   * @param {number} pointerId
   */
  unregisterPointer(pointerId) {
    this.activePointers.delete(pointerId);
    this.needsRender = true;
  }

  /**
   * Fail-Safe: Resets every single button, stick, and trigger to neutral.
   * Essential for safety when tab is blurred, window minimized, disconnected, or cancelled.
   */
  resetAllToNeutral() {
    for (const btn in this.state.buttons) {
      this.state.buttons[btn] = false;
    }
    this.state.sticks.left.x = 0.0;
    this.state.sticks.left.y = 0.0;
    this.state.sticks.right.x = 0.0;
    this.state.sticks.right.y = 0.0;
    this.state.triggers.lt = 0.0;
    this.state.triggers.rt = 0.0;
    this.activePointers.clear();
    this.needsRender = true;

    // Immediately transmit neutral state if connected
    this.scheduleTransmission(true, true);
  }

  /**
   * Schedules or dispatches a controller_state snapshot to the WebSocket client.
   * @param {boolean} immediate - True for discrete events (buttons / release to neutral).
   * @param {boolean} forceSend - True to bypass deduplication (e.g. connect/neutral sync).
   */
  scheduleTransmission(immediate = false, forceSend = false) {
    const conn = this.getConnection();
    if (!conn || !conn.isConnected()) {
      // Do not send controller input while disconnected
      if (this.pendingAnalogTimer) {
        clearTimeout(this.pendingAnalogTimer);
        this.pendingAnalogTimer = null;
      }
      this.lastSentSnapshotKey = null;
      return;
    }

    if (immediate) {
      if (this.pendingAnalogTimer) {
        clearTimeout(this.pendingAnalogTimer);
        this.pendingAnalogTimer = null;
      }
      this.flushTransmission(conn, forceSend);
      return;
    }

    const now = Date.now();
    const elapsed = now - this.lastTransmitTime;

    if (elapsed >= this.analogThrottleMs) {
      if (this.pendingAnalogTimer) {
        clearTimeout(this.pendingAnalogTimer);
        this.pendingAnalogTimer = null;
      }
      this.flushTransmission(conn, forceSend);
    } else if (!this.pendingAnalogTimer) {
      // Trailing timer guarantees the final analog movement position is still sent
      const waitMs = Math.max(1, this.analogThrottleMs - elapsed);
      this.pendingAnalogTimer = setTimeout(() => {
        this.pendingAnalogTimer = null;
        const activeConn = this.getConnection();
        if (activeConn && activeConn.isConnected()) {
          this.flushTransmission(activeConn, false);
        }
      }, waitMs);
    }
  }

  /**
   * Sends the current state if it differs from the last transmitted snapshot.
   */
  flushTransmission(conn, forceSend = false) {
    const snapshot = this.getState();
    const snapshotKey = JSON.stringify(snapshot);

    if (!forceSend && snapshotKey === this.lastSentSnapshotKey) {
      return false; // Avoid sending identical consecutive payloads
    }

    const sent = conn.sendControllerState(snapshot);
    if (sent) {
      this.lastSentSnapshotKey = snapshotKey;
      this.lastTransmitTime = Date.now();
    }
    return sent;
  }

  /**
   * Returns a clean, deep clone of the current controller state.
   */
  getState() {
    return JSON.parse(JSON.stringify(this.state));
  }

  /**
   * Initializes the debug toggle button.
   */
  initDebugUI() {
    if (this.debugElements.toggleBtn) {
      this.debugElements.toggleBtn.addEventListener('click', (e) => {
        e.preventDefault();
        this.toggleDebugPanel();
      });
    }
  }

  /**
   * Toggles debug panel visibility.
   */
  toggleDebugPanel() {
    this.isDebugVisible = !this.isDebugVisible;
    if (this.debugElements.panel) {
      this.debugElements.panel.classList.toggle('hidden', !this.isDebugVisible);
    }
    if (this.debugElements.toggleBtn) {
      this.debugElements.toggleBtn.classList.toggle('active-view', this.isDebugVisible);
    }
    this.needsRender = true;
  }

  /**
   * Smooth render loop using requestAnimationFrame.
   * Avoids unnecessary DOM updates when state hasn't changed.
   */
  startRenderLoop() {
    const loop = () => {
      if (this.needsRender && this.isDebugVisible) {
        this.renderDebugView();
        this.needsRender = false;
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }

  /**
   * Formats a floating-point number with an explicit sign: e.g. +0.45 or -0.80
   * @param {number} val
   */
  formatCoord(val) {
    const sign = val >= 0 ? '+' : '';
    return sign + val.toFixed(2);
  }

  /**
   * Updates the debug panel text and badges to reflect current state.
   */
  renderDebugView() {
    const d = this.debugElements;
    if (!d.panel) return;

    // Pointer count
    if (d.pointerCount) {
      d.pointerCount.textContent = this.activePointers.size.toString();
    }

    // Left stick
    if (d.lsVal) {
      const ls = this.state.sticks.left;
      d.lsVal.textContent = `X: ${this.formatCoord(ls.x)} | Y: ${this.formatCoord(ls.y)}`;
    }

    // Right stick
    if (d.rsVal) {
      const rs = this.state.sticks.right;
      d.rsVal.textContent = `X: ${this.formatCoord(rs.x)} | Y: ${this.formatCoord(rs.y)}`;
    }

    // Triggers
    if (d.triggersVal) {
      const tr = this.state.triggers;
      d.triggersVal.textContent = `LT: ${tr.lt.toFixed(2)} | RT: ${tr.rt.toFixed(2)}`;
    }

    // Pressed buttons list
    if (d.buttonsList) {
      const pressed = [];
      for (const [btn, isPressed] of Object.entries(this.state.buttons)) {
        if (isPressed) {
          pressed.push(btn);
        }
      }

      if (pressed.length === 0) {
        d.buttonsList.innerHTML = '<span class="badge-none">None</span>';
      } else {
        d.buttonsList.innerHTML = pressed
          .map((b) => `<span class="button-badge">${b}</span>`)
          .join('');
      }
    }
  }
}

// Create global instance in browser; export class in Node.js for automated testing
if (typeof window !== 'undefined') {
  window.pocketGamepad = new ControllerStateManager();
}
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { ControllerStateManager };
}
