/**
 * ============================================================================
 * PocketGamepad — Controls & Touch Input Engine
 * Milestone 1: Mobile Controller Interface
 * ============================================================================
 * 
 * This file handles user interaction using the modern Pointer Events API.
 * 
 * Key concepts for beginners:
 * 1. Pointer Events: A unified standard for mouse, touch, and stylus events.
 * 2. pointerId: Each finger touching the screen has a unique number identifier.
 *    This is how we handle simultaneous multi-touch without fingers interfering
 *    with each other!
 * 3. Pointer Capture: By calling element.setPointerCapture(pointerId), that
 *    element continues receiving pointermove and pointerup events even if the
 *    user's finger slips slightly outside the element boundary.
 */

'use strict';

document.addEventListener('DOMContentLoaded', () => {
  const manager = window.pocketGamepad;
  if (!manager) {
    console.error('ControllerStateManager is not initialized.');
    return;
  }

  // Prevent default browser behaviors that ruin gamepad gameplay
  preventBrowserGestures();

  // Initialize all input control subsystems
  initDigitalButtons(manager);
  initJoysticks(manager);
  initAnalogTriggers(manager);
  initFailSafeLifecycle(manager);
});

/**
 * Prevents unwanted page scrolling, double-tap zoom, pull-to-refresh,
 * and long-press context menus.
 */
function preventBrowserGestures() {
  // Disable right-click / long-press context menu
  window.addEventListener('contextmenu', (e) => {
    e.preventDefault();
  }, { passive: false });

  // Prevent multi-touch pinch zoom gestures on iOS/WebKit
  ['gesturestart', 'gesturechange', 'gestureend'].forEach((event) => {
    window.addEventListener(event, (e) => {
      e.preventDefault();
    }, { passive: false });
  });

  // Ensure touch events don't trigger scrolling on the document
  document.addEventListener('touchmove', (e) => {
    if (e.touches.length > 1 || e.target.closest('#gamepad-container')) {
      e.preventDefault();
    }
  }, { passive: false });
}

/**
 * Initializes all digital buttons (A, B, X, Y, LB, RB, Start, Back, Guide, D-Pad).
 * @param {ControllerStateManager} manager
 */
function initDigitalButtons(manager) {
  const buttons = document.querySelectorAll('[data-button]');

  buttons.forEach((btn) => {
    const buttonName = btn.getAttribute('data-button');
    // Map to track which pointerId is currently pressing this button
    let activePointerId = null;

    const handlePress = (e) => {
      e.preventDefault();
      // Only process the first pointer that activates this button
      if (activePointerId !== null) return;

      activePointerId = e.pointerId;
      btn.setPointerCapture(e.pointerId);
      btn.classList.add('pressed');

      manager.registerPointer(e.pointerId);
      manager.setButtonState(buttonName, true);
    };

    const handleRelease = (e) => {
      if (e.pointerId !== activePointerId) return;

      activePointerId = null;
      btn.classList.remove('pressed');

      try {
        if (btn.hasPointerCapture(e.pointerId)) {
          btn.releasePointerCapture(e.pointerId);
        }
      } catch (err) {
        // Pointer capture release safety
      }

      manager.unregisterPointer(e.pointerId);
      manager.setButtonState(buttonName, false);
    };

    btn.addEventListener('pointerdown', handlePress);
    btn.addEventListener('pointerup', handleRelease);
    btn.addEventListener('pointercancel', handleRelease);
    btn.addEventListener('lostpointercapture', handleRelease);
  });
}

/**
 * Initializes the Left and Right Analog Joysticks.
 * Handles continuous pointer tracking, circular clamping, coordinate
 * normalization, and automatic centering on release.
 * 
 * Math breakdown:
 * - Center: (centerX, centerY)
 * - Displacement: dx = clientX - centerX, dy = clientY - centerY
 * - Distance: d = sqrt(dx^2 + dy^2)
 * - Maximum allowable radius: maxRadius
 * - Normalized X: clamped(dx / maxRadius) -> range [-1.0, 1.0]
 * - Normalized Y: clamped(dy / maxRadius) -> range [-1.0, 1.0]
 * 
 * @param {ControllerStateManager} manager
 */
function initJoysticks(manager) {
  const stickBases = document.querySelectorAll('.joystick-base[data-stick]');

  stickBases.forEach((base) => {
    const stickName = base.getAttribute('data-stick'); // 'left' or 'right'
    const nub = base.querySelector('.joystick-nub');
    if (!nub) return;

    let activePointerId = null;
    let baseRect = null;
    let centerX = 0;
    let centerY = 0;
    let maxRadius = 0;

    /**
     * Updates the base dimensions and center point.
     * Recalculated on pointerdown to adapt to dynamic window sizes or rotations.
     */
    const updateGeometry = () => {
      baseRect = base.getBoundingClientRect();
      centerX = baseRect.left + baseRect.width / 2;
      centerY = baseRect.top + baseRect.height / 2;
      // Allow nub to travel up to the edge of the base
      const nubRadius = nub.offsetWidth / 2;
      maxRadius = (baseRect.width / 2) - (nubRadius * 0.4);
      if (maxRadius <= 0) maxRadius = baseRect.width / 2;
    };

    /**
     * Calculates displacement and updates both the visual nub position
     * and the normalized state values.
     */
    const processPointerPosition = (clientX, clientY) => {
      const deltaX = clientX - centerX;
      const deltaY = clientY - centerY;
      const distance = Math.hypot(deltaX, deltaY);

      let clampedDisplacementX = deltaX;
      let clampedDisplacementY = deltaY;

      // If the pointer moves outside the maximum radius, clamp it to the circle perimeter
      if (distance > maxRadius && distance > 0) {
        const angle = Math.atan2(deltaY, deltaX);
        clampedDisplacementX = Math.cos(angle) * maxRadius;
        clampedDisplacementY = Math.sin(angle) * maxRadius;
      }

      // Visually move the joystick nub
      nub.style.transform = `translate(${clampedDisplacementX.toFixed(1)}px, ${clampedDisplacementY.toFixed(1)}px)`;

      // Normalized coordinates: -1.0 to 1.0
      // In screen pixels, deltaY > 0 is downwards and deltaY < 0 is upwards.
      // This directly fulfills the requirement:
      // Negative Y = Up, Positive Y = Down.
      const normX = clampedDisplacementX / maxRadius;
      const normY = clampedDisplacementY / maxRadius;

      manager.setStickState(stickName, normX, normY);
    };

    const handlePointerDown = (e) => {
      e.preventDefault();
      if (activePointerId !== null) return;

      activePointerId = e.pointerId;
      base.setPointerCapture(e.pointerId);
      base.classList.add('active');

      updateGeometry();
      manager.registerPointer(e.pointerId);
      processPointerPosition(e.clientX, e.clientY);
    };

    const handlePointerMove = (e) => {
      if (e.pointerId !== activePointerId) return;
      e.preventDefault();
      processPointerPosition(e.clientX, e.clientY);
    };

    const handlePointerRelease = (e) => {
      if (e.pointerId !== activePointerId) return;

      activePointerId = null;
      base.classList.remove('active');

      try {
        if (base.hasPointerCapture(e.pointerId)) {
          base.releasePointerCapture(e.pointerId);
        }
      } catch (err) {
        // Safe capture release
      }

      // Smoothly snap nub back to exact center (0, 0)
      nub.style.transform = 'translate(0px, 0px)';

      manager.unregisterPointer(e.pointerId);
      manager.setStickState(stickName, 0.0, 0.0);
    };

    base.addEventListener('pointerdown', handlePointerDown);
    base.addEventListener('pointermove', handlePointerMove);
    base.addEventListener('pointerup', handlePointerRelease);
    base.addEventListener('pointercancel', handlePointerRelease);
    base.addEventListener('lostpointercapture', handlePointerRelease);
  });
}

/**
 * Initializes the LT and RT analog triggers.
 * Provides gradual pressure input values ranging from 0.0 to 1.0.
 * 
 * Interaction design:
 * - Touching anywhere on the trigger track sets the value proportional to depth.
 * - Dragging downwards increases pressure towards 1.0; dragging upwards decreases towards 0.0.
 * - Releasing resets the value immediately to 0.0.
 * 
 * @param {ControllerStateManager} manager
 */
function initAnalogTriggers(manager) {
  const triggers = document.querySelectorAll('.trigger-container[data-trigger]');

  triggers.forEach((trigger) => {
    const triggerName = trigger.getAttribute('data-trigger'); // 'lt' or 'rt'
    const fillEl = document.getElementById(`fill-${triggerName}`);
    const valEl = document.getElementById(`val-${triggerName}`);

    let activePointerId = null;
    let trackRect = null;

    const updateTriggerValue = (value) => {
      const clamped = Math.max(0.0, Math.min(1.0, value));
      if (fillEl) {
        fillEl.style.height = `${(clamped * 100).toFixed(1)}%`;
      }
      if (valEl) {
        valEl.textContent = clamped.toFixed(2);
      }
      manager.setTriggerState(triggerName, clamped);
    };

    const calculateDepth = (clientY) => {
      if (!trackRect) trackRect = trigger.getBoundingClientRect();
      // Calculate depth from top of trigger container to bottom
      const offsetY = clientY - trackRect.top;
      const progress = offsetY / trackRect.height;
      return Math.max(0.0, Math.min(1.0, progress));
    };

    const handlePointerDown = (e) => {
      e.preventDefault();
      if (activePointerId !== null) return;

      activePointerId = e.pointerId;
      trigger.setPointerCapture(e.pointerId);
      trigger.classList.add('pressed');
      trackRect = trigger.getBoundingClientRect();

      manager.registerPointer(e.pointerId);

      // On tap, initial value is calculated from position, ensuring at least subtle feedback
      const initialDepth = Math.max(0.2, calculateDepth(e.clientY));
      updateTriggerValue(initialDepth);
    };

    const handlePointerMove = (e) => {
      if (e.pointerId !== activePointerId) return;
      e.preventDefault();
      const depth = calculateDepth(e.clientY);
      updateTriggerValue(depth);
    };

    const handlePointerRelease = (e) => {
      if (e.pointerId !== activePointerId) return;

      activePointerId = null;
      trigger.classList.remove('pressed');

      try {
        if (trigger.hasPointerCapture(e.pointerId)) {
          trigger.releasePointerCapture(e.pointerId);
        }
      } catch (err) {
        // Safe capture release
      }

      updateTriggerValue(0.0);
      manager.unregisterPointer(e.pointerId);
    };

    trigger.addEventListener('pointerdown', handlePointerDown);
    trigger.addEventListener('pointermove', handlePointerMove);
    trigger.addEventListener('pointerup', handlePointerRelease);
    trigger.addEventListener('pointercancel', handlePointerRelease);
    trigger.addEventListener('lostpointercapture', handlePointerRelease);
  });
}

/**
 * Fail-Safe: Resets visual controls and controller state to neutral
 * if the browser window loses focus, becomes hidden, or is minimized.
 * @param {ControllerStateManager} manager
 */
function initFailSafeLifecycle(manager) {
  const resetAllVisuals = () => {
    // 1. Reset state manager
    manager.resetAllToNeutral();

    // 2. Reset buttons visual pressed state
    document.querySelectorAll('.pressed').forEach((el) => {
      el.classList.remove('pressed');
    });

    // 3. Reset joystick nubs
    document.querySelectorAll('.joystick-nub').forEach((nub) => {
      nub.style.transform = 'translate(0px, 0px)';
    });
    document.querySelectorAll('.joystick-base').forEach((base) => {
      base.classList.remove('active');
    });

    // 4. Reset triggers
    ['lt', 'rt'].forEach((trig) => {
      const fill = document.getElementById(`fill-${trig}`);
      const val = document.getElementById(`val-${trig}`);
      if (fill) fill.style.height = '0%';
      if (val) val.textContent = '0.00';
    });
  };

  // Reset when user switches tabs or locks the phone
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      resetAllVisuals();
    }
  });

  // Reset when window loses focus or orientation changes
  window.addEventListener('blur', resetAllVisuals);
  window.addEventListener('orientationchange', resetAllVisuals);
}

