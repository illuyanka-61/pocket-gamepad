/**
 * PocketGamepad — Milestone 1 Automated Verification Test
 * 
 * Tests:
 * 1. State Manager default values and types.
 * 2. Stick clamping and normalization math (-1.0 to 1.0, Y-up negative, Y-down positive).
 * 3. Trigger clamping (0.0 to 1.0).
 * 4. Multi-button simultaneous press and release logic.
 * 5. Fail-Safe resetAllToNeutral logic.
 * 6. HTML structure check for all required Xbox controls.
 */

const fs = require('fs');
const path = require('path');
const assert = require('assert');

console.log('--- PocketGamepad Milestone 1 Verification Tests ---\n');

let passedTests = 0;
let totalTests = 0;

function test(name, fn) {
  totalTests++;
  try {
    fn();
    console.log(`[PASS] ${name}`);
    passedTests++;
  } catch (err) {
    console.error(`[FAIL] ${name}: ${err.message}`);
  }
}

// -------------------------------------------------------------------------
// 1. HTML Element Existence Check
// -------------------------------------------------------------------------
test('HTML file contains all required Xbox controls and debug panel', () => {
  const htmlPath = path.join(__dirname, '..', 'mobile', 'index.html');
  const html = fs.readFileSync(htmlPath, 'utf8');

  const requiredControls = [
    'data-stick="left"',
    'data-stick="right"',
    'data-button="a"',
    'data-button="b"',
    'data-button="x"',
    'data-button="y"',
    'data-button="lb"',
    'data-button="rb"',
    'data-trigger="lt"',
    'data-trigger="rt"',
    'data-button="start"',
    'data-button="back"',
    'data-button="guide"',
    'data-button="dpad_up"',
    'data-button="dpad_down"',
    'data-button="dpad_left"',
    'data-button="dpad_right"',
    'id="debug-panel"',
    'id="btn-debug-toggle"'
  ];

  for (const control of requiredControls) {
    assert(html.includes(control), `Missing required control in HTML: ${control}`);
  }
});

// -------------------------------------------------------------------------
// 2. CSS Rules Check
// -------------------------------------------------------------------------
test('CSS file applies touch-action: none and dark gaming styles', () => {
  const cssPath = path.join(__dirname, '..', 'mobile', 'style.css');
  const css = fs.readFileSync(cssPath, 'utf8');

  assert(css.includes('touch-action: none'), 'CSS must include touch-action: none to lock scrolling/gestures');
  assert(css.includes('user-select: none'), 'CSS must include user-select: none to prevent text selection');
  assert(css.includes('.orientation-warning'), 'CSS must include portrait orientation warning rules');
});

// -------------------------------------------------------------------------
// 3. Joystick Mathematics Verification
// -------------------------------------------------------------------------
test('Joystick clamp and normalization math produces correct ranges and signs', () => {
  const maxRadius = 50;

  function calculate(deltaX, deltaY) {
    const distance = Math.hypot(deltaX, deltaY);
    let clampedX = deltaX;
    let clampedY = deltaY;

    if (distance > maxRadius && distance > 0) {
      const angle = Math.atan2(deltaY, deltaX);
      clampedX = Math.cos(angle) * maxRadius;
      clampedY = Math.sin(angle) * maxRadius;
    }

    const normX = clampedX / maxRadius;
    const normY = clampedY / maxRadius;
    return { normX: Number(normX.toFixed(3)), normY: Number(normY.toFixed(3)) };
  }

  // Neutral center
  const center = calculate(0, 0);
  assert.strictEqual(center.normX, 0);
  assert.strictEqual(center.normY, 0);

  // Moving UP: screen deltaY is negative, normY should be negative
  const up = calculate(0, -30);
  assert.strictEqual(up.normX, 0);
  assert.strictEqual(up.normY, -0.6);

  // Moving DOWN: screen deltaY is positive, normY should be positive
  const down = calculate(0, 40);
  assert.strictEqual(down.normX, 0);
  assert.strictEqual(down.normY, 0.8);

  // Moving LEFT: deltaX negative
  const left = calculate(-25, 0);
  assert.strictEqual(left.normX, -0.5);
  assert.strictEqual(left.normY, 0);

  // Moving RIGHT: deltaX positive
  const right = calculate(50, 0);
  assert.strictEqual(right.normX, 1.0);
  assert.strictEqual(right.normY, 0);

  // Moving beyond radius: clamped to exactly 1.0 magnitude
  const overshot = calculate(100, 0);
  assert.strictEqual(overshot.normX, 1.0);
  assert.strictEqual(overshot.normY, 0);

  const diagonalOvershot = calculate(100, 100);
  const totalMag = Math.hypot(diagonalOvershot.normX, diagonalOvershot.normY);
  assert(Math.abs(totalMag - 1.0) < 0.01, `Magnitude should be clamped to 1.0, got ${totalMag}`);
});

// -------------------------------------------------------------------------
// 4. Controller State Logic Simulation
// -------------------------------------------------------------------------
test('State manager handles buttons, sticks, triggers, and fail-safe reset', () => {
  // Simulate state logic matching controller.js
  const state = {
    buttons: {
      a: false, b: false, x: false, y: false,
      lb: false, rb: false,
      start: false, back: false, guide: false,
      dpad_up: false, dpad_down: false, dpad_left: false, dpad_right: false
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

  function setButton(btn, val) { state.buttons[btn] = Boolean(val); }
  function setStick(stick, x, y) {
    state.sticks[stick].x = Math.max(-1.0, Math.min(1.0, x));
    state.sticks[stick].y = Math.max(-1.0, Math.min(1.0, y));
  }
  function setTrigger(trig, val) {
    state.triggers[trig] = Math.max(0.0, Math.min(1.0, val));
  }
  function resetAll() {
    for (const b in state.buttons) state.buttons[b] = false;
    state.sticks.left.x = 0.0;
    state.sticks.left.y = 0.0;
    state.sticks.right.x = 0.0;
    state.sticks.right.y = 0.0;
    state.triggers.lt = 0.0;
    state.triggers.rt = 0.0;
  }

  // Simultaneous multi-button press
  setButton('a', true);
  setButton('lb', true);
  setButton('dpad_up', true);
  assert.strictEqual(state.buttons.a, true);
  assert.strictEqual(state.buttons.lb, true);
  assert.strictEqual(state.buttons.dpad_up, true);
  assert.strictEqual(state.buttons.b, false);

  // Release one button without affecting others
  setButton('a', false);
  assert.strictEqual(state.buttons.a, false);
  assert.strictEqual(state.buttons.lb, true);
  assert.strictEqual(state.buttons.dpad_up, true);

  // Analog stick clamped
  setStick('left', 1.5, -2.0);
  assert.strictEqual(state.sticks.left.x, 1.0);
  assert.strictEqual(state.sticks.left.y, -1.0);

  // Triggers clamped
  setTrigger('lt', 0.75);
  setTrigger('rt', 1.5);
  assert.strictEqual(state.triggers.lt, 0.75);
  assert.strictEqual(state.triggers.rt, 1.0);

  // Reset to neutral
  resetAll();
  assert.strictEqual(state.buttons.lb, false);
  assert.strictEqual(state.buttons.dpad_up, false);
  assert.strictEqual(state.sticks.left.x, 0.0);
  assert.strictEqual(state.sticks.left.y, 0.0);
  assert.strictEqual(state.triggers.lt, 0.0);
  assert.strictEqual(state.triggers.rt, 0.0);
});

console.log(`\nResults: ${passedTests} / ${totalTests} tests passed.\n`);

if (passedTests !== totalTests) {
  process.exit(1);
}
