/**
 * PocketGamepad — Milestone 4 Mobile Client Input Streaming Tests
 *
 * Tests the actual ControllerStateManager class from mobile/js/controller.js
 * and verifies mobile/js/connection.js protocol integration.
 */

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { ControllerStateManager } = require('../mobile/js/controller.js');

console.log('--- PocketGamepad Milestone 4 Mobile Streaming Tests ---\n');

let passed = 0;
let total = 0;

async function runTest(name, fn) {
  total++;
  try {
    await fn();
    console.log(`[PASS] ${name}`);
    passed++;
  } catch (err) {
    console.error(`[FAIL] ${name}: ${err.stack || err.message}`);
  }
}

class MockConnection {
  constructor(connected = false) {
    this.connected = connected;
    this.sentStates = [];
  }
  isConnected() {
    return this.connected;
  }
  sendControllerState(state) {
    if (!this.connected) return false;
    this.sentStates.push(JSON.parse(JSON.stringify(state)));
    return true;
  }
}

(async () => {
  await runTest('Does NOT send controller messages while disconnected', async () => {
    const conn = new MockConnection(false);
    const mgr = new ControllerStateManager(conn);

    mgr.setButtonState('a', true);
    mgr.setStickState('left', 0.8, -0.5);
    mgr.setTriggerState('rt', 0.9);
    mgr.resetAllToNeutral();

    assert.strictEqual(conn.sentStates.length, 0);
  });

  await runTest('Every digital button press and release sends immediately', async () => {
    const conn = new MockConnection(true);
    const mgr = new ControllerStateManager(conn);

    const buttons = [
      'a', 'b', 'x', 'y',
      'dpad_up', 'dpad_down', 'dpad_left', 'dpad_right',
      'lb', 'rb', 'start', 'back', 'guide'
    ];

    for (const btn of buttons) {
      mgr.setButtonState(btn, true);
      const lastPress = conn.sentStates[conn.sentStates.length - 1];
      assert.strictEqual(lastPress.buttons[btn], true, `Button ${btn} press not sent`);

      mgr.setButtonState(btn, false);
      const lastRelease = conn.sentStates[conn.sentStates.length - 1];
      assert.strictEqual(lastRelease.buttons[btn], false, `Button ${btn} release not sent`);
    }

    assert.strictEqual(conn.sentStates.length, buttons.length * 2);
  });

  await runTest('Simultaneous presses + duplicate skipping work cleanly', async () => {
    const conn = new MockConnection(true);
    const mgr = new ControllerStateManager(conn);

    mgr.setButtonState('a', true);
    mgr.setButtonState('lb', true);
    mgr.setButtonState('a', true); // Duplicate press -> must be ignored!

    assert.strictEqual(conn.sentStates.length, 2);
    const latest = conn.sentStates[1];
    assert.strictEqual(latest.buttons.a, true);
    assert.strictEqual(latest.buttons.lb, true);
  });

  await runTest('Analog stick throttling delivers latest point and immediate center reset', async () => {
    const conn = new MockConnection(true);
    const mgr = new ControllerStateManager(conn);

    // Rapid stream of stick updates within < 5ms
    mgr.setStickState('left', 0.1, -0.1);
    mgr.setStickState('left', 0.3, -0.3);
    mgr.setStickState('left', 0.6, -0.6);

    // First sent immediately; subsequent bursts wait for trailing ~16ms timer
    assert.strictEqual(conn.sentStates.length, 1);
    assert.deepStrictEqual(conn.sentStates[0].sticks.left, { x: 0.1, y: -0.1 });

    // Wait 30ms for trailing analog flush to deliver 0.6, -0.6
    await new Promise((r) => setTimeout(r, 30));
    assert.strictEqual(conn.sentStates.length, 2);
    assert.deepStrictEqual(conn.sentStates[1].sticks.left, { x: 0.6, y: -0.6 });

    // Immediate center release must bypass throttle immediately!
    mgr.setStickState('left', 0.0, 0.0);
    assert.strictEqual(conn.sentStates.length, 3);
    assert.deepStrictEqual(conn.sentStates[2].sticks.left, { x: 0.0, y: 0.0 });
  });

  await runTest('Triggers clamp to [0.0, 1.0], handle NaN safely, and release immediately', async () => {
    const conn = new MockConnection(true);
    const mgr = new ControllerStateManager(conn);

    mgr.setTriggerState('lt', 1.75);
    assert.strictEqual(mgr.getState().triggers.lt, 1.0);
    assert.strictEqual(conn.sentStates[conn.sentStates.length - 1].triggers.lt, 1.0);

    // Immediate zero release
    mgr.setTriggerState('lt', 0.0);
    assert.strictEqual(conn.sentStates[conn.sentStates.length - 1].triggers.lt, 0.0);

    // NaN clamped safely to 0
    mgr.setTriggerState('rt', NaN);
    assert.strictEqual(mgr.getState().triggers.rt, 0.0);
  });

  await runTest('resetAllToNeutral sends clean neutral state immediately', async () => {
    const conn = new MockConnection(true);
    const mgr = new ControllerStateManager(conn);

    mgr.setButtonState('x', true);
    mgr.setStickState('right', -0.5, 0.5);
    mgr.setTriggerState('rt', 0.8);

    mgr.resetAllToNeutral();
    const last = conn.sentStates[conn.sentStates.length - 1];
    assert.strictEqual(last.buttons.x, false);
    assert.deepStrictEqual(last.sticks.right, { x: 0, y: 0 });
    assert.strictEqual(last.triggers.rt, 0);
  });

  await runTest('mobile/js/connection.js defines controller_state protocol & heartbeat', async () => {
    const connPath = path.join(__dirname, '..', 'mobile', 'js', 'connection.js');
    const code = fs.readFileSync(connPath, 'utf8');
    assert(code.includes("type: 'controller_state'"));
    assert(code.includes('sendControllerState('));
    assert(code.includes('startHeartbeat()'));
    assert(code.includes('resetAllToNeutral'));
  });

  console.log(`\nResults: ${passed} / ${total} tests passed.\n`);
  if (passed !== total) {
    process.exit(1);
  }
})();
