/**
 * ============================================================================
 * PocketGamepad — Mobile WebSocket Connection Engine
 * Milestone 3: Phone-to-Laptop Communication
 * ============================================================================
 * 
 * This module manages the real-time WebSocket connection from the mobile
 * phone browser to the Windows desktop receiver over the local Wi-Fi network.
 * 
 * Key concepts for beginners:
 * 1. WebSockets: A persistent, bi-directional TCP connection. Once opened,
 *    either the phone or laptop can send data at any time without reconnecting.
 * 2. Handshake: When connecting, the phone sends a 'hello' message and the
 *    laptop replies with 'welcome' to confirm both sides understand the protocol.
 * 3. Controlled Reconnection: If Wi-Fi briefly drops, we attempt to reconnect
 *    a limited number of times (with pauses in between) instead of spamming
 *    the network in an uncontrolled loop.
 */

'use strict';

class ConnectionManager {
  constructor() {
    this.socket = null;
    this.status = 'disconnected'; // 'disconnected' | 'connecting' | 'connected' | 'error'
    this.serverUrl = this.getDefaultServerUrl();

    // Reconnection control
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 3;
    this.reconnectDelayMs = 2500;
    this.reconnectTimer = null;
    this.intentionalClose = false;

    // Callbacks for UI updates
    this.statusListeners = [];
    this.messageListeners = [];

    // Diagnostics & Heartbeat
    this.lastLatencyMs = null;
    this.lastSentAt = 0;
    this.heartbeatIntervalMs = 2000;
    this.heartbeatTimer = null;
  }

  /**
   * Returns true if the WebSocket is currently open and ready to send.
   */
  isConnected() {
    return Boolean(this.socket && this.socket.readyState === WebSocket.OPEN);
  }

  /**
   * Automatically infers the default WebSocket URL:
   * 1. If stored in localStorage, use saved preference.
   * 2. If loaded from an HTTP server (e.g. http://192.168.1.50:8000), use that same hostname on port 8765.
   * 3. Fallback to 127.0.0.1:8765.
   */
  getDefaultServerUrl() {
    const saved = localStorage.getItem('pocketgamepad_server_url');
    if (saved) return saved;

    const hostname = window.location.hostname || '127.0.0.1';
    return `ws://${hostname}:8765`;
  }

  /**
   * Sets the target server address and saves it locally.
   * @param {string} url - e.g. "ws://192.168.1.50:8765"
   */
  setServerUrl(url) {
    if (!url.startsWith('ws://') && !url.startsWith('wss://')) {
      url = 'ws://' + url;
    }
    this.serverUrl = url.trim();
    localStorage.setItem('pocketgamepad_server_url', this.serverUrl);
  }

  /**
   * Initiates a WebSocket connection to the desktop receiver.
   */
  connect(url = null) {
    if (url) {
      this.setServerUrl(url);
    }

    // Do nothing if already connected or actively connecting
    if (this.socket && (this.socket.readyState === WebSocket.OPEN || this.socket.readyState === WebSocket.CONNECTING)) {
      console.log('[Connection] Already connecting or connected.');
      return;
    }

    this.clearReconnectTimer();
    this.intentionalClose = false;
    this.updateStatus('connecting');

    console.log(`[Connection] Opening WebSocket to ${this.serverUrl}...`);

    try {
      this.socket = new WebSocket(this.serverUrl);
    } catch (err) {
      console.error('[Connection] Failed to instantiate WebSocket:', err);
      this.updateStatus('error', err.message);
      return;
    }

    this.socket.onopen = (e) => {
      console.log('[Connection] WebSocket connected successfully!');
      this.reconnectAttempts = 0;
      this.updateStatus('connected');

      // Send initial handshake
      this.send({
        type: 'hello',
        client: 'PocketGamepad-Mobile',
        version: '1.0',
        timestamp: Date.now() / 1000
      });

      // Reset local controller state and sync neutral snapshot on connect/reconnect
      if (window.pocketGamepad && typeof window.pocketGamepad.resetAllToNeutral === 'function') {
        window.pocketGamepad.resetAllToNeutral();
      }
      this.startHeartbeat();
    };

    this.socket.onmessage = (e) => {
      this.handleIncomingMessage(e.data);
    };

    this.socket.onerror = (e) => {
      console.warn('[Connection] WebSocket error encountered.');
      this.updateStatus('error');
    };

    this.socket.onclose = (e) => {
      console.log(`[Connection] Closed (code: ${e.code}, wasClean: ${e.wasClean})`);
      this.stopHeartbeat();
      this.socket = null;
      this.updateStatus('disconnected');

      // Ensure local controller state does not remain held across disconnects
      if (window.pocketGamepad && typeof window.pocketGamepad.resetAllToNeutral === 'function') {
        window.pocketGamepad.resetAllToNeutral();
      }

      // Attempt controlled reconnection if closure was unexpected
      if (!this.intentionalClose && this.reconnectAttempts < this.maxReconnectAttempts) {
        this.reconnectAttempts++;
        console.log(`[Connection] Reconnection attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts} in ${this.reconnectDelayMs}ms...`);
        this.reconnectTimer = setTimeout(() => {
          this.connect();
        }, this.reconnectDelayMs);
      }
    };
  }

  /**
   * Closes the active connection cleanly, resetting inputs to neutral first.
   */
  disconnect() {
    this.intentionalClose = true;
    this.clearReconnectTimer();
    this.stopHeartbeat();
    this.reconnectAttempts = 0;

    if (this.socket) {
      if (window.pocketGamepad && typeof window.pocketGamepad.resetAllToNeutral === 'function') {
        window.pocketGamepad.resetAllToNeutral();
      }
      console.log('[Connection] Disconnecting intentionally...');
      this.socket.close(1000, 'User requested disconnect');
      this.socket = null;
    }

    this.updateStatus('disconnected');
  }

  /**
   * Starts periodic keepalive pings while idle so the laptop does not time out.
   */
  startHeartbeat() {
    this.stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      if (!this.isConnected()) return;
      const idleMs = Date.now() - this.lastSentAt;
      if (idleMs >= 1500) {
        this.send({
          type: 'ping',
          timestamp: Date.now() / 1000
        });
      }
    }, this.heartbeatIntervalMs);
  }

  /**
   * Stops the keepalive timer.
   */
  stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  /**
   * Clears any scheduled reconnect timers.
   */
  clearReconnectTimer() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  /**
   * Sends a JavaScript object as a JSON string over the WebSocket.
   * @param {object} obj - Object containing a 'type' property
   * @param {boolean} silentIfDisconnected - Suppress warning when offline
   */
  send(obj, silentIfDisconnected = false) {
    if (!this.isConnected()) {
      if (!silentIfDisconnected) {
        console.warn('[Connection] Cannot send: WebSocket is not open.');
      }
      return false;
    }

    try {
      const jsonStr = JSON.stringify(obj);
      this.socket.send(jsonStr);
      this.lastSentAt = Date.now();
      return true;
    } catch (err) {
      console.error('[Connection] Send failed:', err);
      return false;
    }
  }

  /**
   * Milestone 4: Sends the canonical controller state snapshot over WebSocket.
   * Silently returns false if not connected so offline touchscreen usage stays clean.
   * @param {object} controllerState - { buttons, sticks, triggers }
   */
  sendControllerState(controllerState) {
    if (!this.isConnected()) {
      return false;
    }

    const payload = {
      type: 'controller_state',
      version: '1.0',
      timestamp: Date.now() / 1000,
      buttons: controllerState.buttons,
      sticks: controllerState.sticks,
      triggers: controllerState.triggers
    };

    return this.send(payload, true);
  }

  /**
   * Milestone 3: Sends a test ping message to the desktop receiver.
   * @param {string} messageText
   */
  sendTestMessage(messageText = 'Hello from mobile controller!') {
    const sent = this.send({
      type: 'test',
      message: messageText,
      timestamp: Date.now() / 1000
    });

    if (sent) {
      console.log(`[Connection] Test message sent: "${messageText}"`);
    }
    return sent;
  }

  /**
   * Processes and validates incoming JSON messages from the server.
   */
  handleIncomingMessage(rawData) {
    try {
      const data = JSON.parse(rawData);
      const msgType = data.type;

      if (msgType === 'welcome') {
        console.log(`[Connection] Handshake complete with ${data.server} (client IP: ${data.client_ip})`);
      } else if (msgType === 'ack') {
        console.log(`[Connection] Acknowledgment received for: "${data.echo}"`);
      } else if (msgType === 'pong') {
        if (data.client_timestamp) {
          this.lastLatencyMs = Math.round((Date.now() / 1000 - data.client_timestamp) * 1000);
        }
      } else if (msgType === 'error') {
        console.warn(`[Connection] Server reported error: ${data.message}`);
      }

      // Notify message subscribers (for UI display)
      this.notifyMessage(data);
    } catch (err) {
      console.error('[Connection] Failed to parse server message:', err);
    }
  }

  /**
   * Updates state and notifies registered UI listeners.
   */
  updateStatus(newStatus, errorDetails = null) {
    this.status = newStatus;
    this.statusListeners.forEach((callback) => {
      try {
        callback(newStatus, errorDetails);
      } catch (err) {
        console.error('[Connection] Status listener error:', err);
      }
    });
  }

  notifyMessage(msg) {
    this.messageListeners.forEach((callback) => {
      try {
        callback(msg);
      } catch (err) {
        console.error('[Connection] Message listener error:', err);
      }
    });
  }

  onStatusChange(callback) {
    this.statusListeners.push(callback);
  }

  onMessage(callback) {
    this.messageListeners.push(callback);
  }
}

// Global instance for the mobile interface
window.pocketConnection = new ConnectionManager();

/**
 * Initializes the user interface bindings for the connection pill and modal.
 */
function initConnectionUI() {
  const manager = window.pocketConnection;
  const statusPill = document.getElementById('btn-connection-toggle');
  const statusDot = document.getElementById('status-dot');
  const statusText = document.getElementById('status-text');

  const modal = document.getElementById('connection-modal');
  const closeBtn = document.getElementById('btn-modal-close');
  const urlInput = document.getElementById('input-server-url');
  const connectBtn = document.getElementById('btn-modal-connect');
  const disconnectBtn = document.getElementById('btn-modal-disconnect');
  const testBtn = document.getElementById('btn-modal-test');
  const feedback = document.getElementById('test-feedback');

  if (urlInput) {
    urlInput.value = manager.serverUrl;
  }

  // Toggle modal on status pill click
  if (statusPill && modal) {
    statusPill.addEventListener('click', () => {
      modal.classList.toggle('hidden');
    });
  }

  // Close modal
  if (closeBtn && modal) {
    closeBtn.addEventListener('click', () => {
      modal.classList.add('hidden');
    });
  }

  // Connect button
  if (connectBtn && urlInput) {
    connectBtn.addEventListener('click', () => {
      manager.connect(urlInput.value);
    });
  }

  // Disconnect button
  if (disconnectBtn) {
    disconnectBtn.addEventListener('click', () => {
      manager.disconnect();
    });
  }

  // Test button
  if (testBtn) {
    testBtn.addEventListener('click', () => {
      if (manager.status !== 'connected') {
        if (feedback) {
          feedback.textContent = 'Please connect to server first.';
          feedback.style.color = '#f59e0b';
        }
        return;
      }
      if (feedback) {
        feedback.textContent = 'Sending test message...';
        feedback.style.color = '#94a3b8';
      }
      manager.sendTestMessage('Test message from phone!');
    });
  }

  // Handle status changes in the UI
  manager.onStatusChange((status, errorDetails) => {
    if (statusDot) {
      statusDot.className = 'status-dot ' + status;
    }
    if (statusText) {
      const labels = {
        connected: 'Connected',
        connecting: 'Connecting...',
        disconnected: 'Disconnected',
        error: 'Error'
      };
      statusText.textContent = labels[status] || status;
    }
    if (feedback && status === 'disconnected') {
      feedback.textContent = 'Disconnected from server.';
      feedback.style.color = '#94a3b8';
    }
  });

  // Handle message acknowledgments in the UI
  manager.onMessage((msg) => {
    if (!feedback) return;
    if (msg.type === 'ack') {
      const timeStr = new Date().toLocaleTimeString();
      feedback.textContent = `[${timeStr}] Laptop acknowledged: "${msg.echo}"`;
      feedback.style.color = '#22c55e';
    } else if (msg.type === 'welcome') {
      feedback.textContent = `Connected to ${msg.server} (Your IP: ${msg.client_ip})`;
      feedback.style.color = '#38bdf8';
    } else if (msg.type === 'error') {
      feedback.textContent = `Server Error: ${msg.message}`;
      feedback.style.color = '#ef4444';
    }
  });
}

document.addEventListener('DOMContentLoaded', initConnectionUI);
