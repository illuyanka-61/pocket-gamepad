# PocketGamepad Wire Protocol Specification (v1.0)

This document defines the JSON message formats exchanged between the Android mobile browser client (`mobile/js/connection.js`, `mobile/js/controller.js`) and the Windows desktop Python receiver (`desktop/server.py`, `desktop/input_processor.py`).

## Transport Rules

- **Transport:** WebSocket (`ws://<laptop-local-ip>:8765`) over local Wi-Fi only.
- **Encoding:** UTF-8 JSON object (`{ ... }`).
- **Maximum Message Size:** `4096` bytes (`MAX_MESSAGE_BYTES`). Larger WebSocket frames are closed with RFC 6455 status `1009` (Message Too Big).
- **Stale Connection Detection:** The mobile client sends a `ping` heartbeat every ~2 seconds when idle. If the desktop receiver receives no valid message for `6.0` seconds, it closes the connection and resets all controller inputs to neutral.

---

## 1. Mobile -> Desktop: `controller_state`

Transmitted whenever buttons change (immediately), sticks/triggers move (throttled up to ~60 Hz), or controls return to neutral/center (immediately).

```json
{
  "type": "controller_state",
  "version": "1.0",
  "timestamp": 1700000000.123,
  "buttons": {
    "a": false,
    "b": false,
    "x": false,
    "y": false,
    "lb": false,
    "rb": false,
    "start": false,
    "back": false,
    "guide": false,
    "dpad_up": false,
    "dpad_down": false,
    "dpad_left": false,
    "dpad_right": false
  },
  "sticks": {
    "left": { "x": 0.0, "y": 0.0 },
    "right": { "x": 0.0, "y": 0.0 }
  },
  "triggers": {
    "lt": 0.0,
    "rt": 0.0
  }
}
```

### Validation Rules Enforced on Desktop (`desktop/input_processor.py`)

1. **Buttons (`buttons`):**
   - Core 12 keys (`a`, `b`, `x`, `y`, `lb`, `rb`, `start`, `back`, `dpad_up`, `dpad_down`, `dpad_left`, `dpad_right`) are required; `guide` is accepted and defaults to `false` if omitted.
   - All button values must be strict JSON booleans (`true` or `false`). Unknown keys are rejected.
2. **Joysticks (`sticks.left`, `sticks.right`):**
   - Must define finite numbers `x` and `y` in range `[-1.0, 1.0]`.
   - `y < 0` represents **Up**; `y > 0` represents **Down**.
   - Non-numeric values, booleans, `NaN`, `Infinity`, and out-of-range coordinates are rejected.
   - Desktop applies circular magnitude clamping (unit radius `1.0`) and scaled radial dead-zone filtering (`0.05` default).
3. **Triggers (`triggers.lt`, `triggers.rt`):**
   - Must define finite numbers in range `[0.0, 1.0]`.
   - Values outside range, `NaN`, `Infinity`, or non-numeric types are rejected.
   - Desktop applies trigger dead-zone filtering (`0.02` default).

---

## 2. Diagnostic & Lifecycle Messages (Preserved from Milestone 3)

### `hello` (Mobile -> Desktop) -> `welcome` (Desktop -> Mobile)
Identifies the client upon WebSocket connection.

### `ping` (Mobile -> Desktop) -> `pong` (Desktop -> Mobile)
Keepalive and latency measurement heartbeat.

### `test` (Mobile -> Desktop) -> `ack` (Desktop -> Mobile)
Diagnostic connectivity test message echoed back by the desktop receiver.

### `error` (Desktop -> Mobile)
Sent when a message fails JSON parsing, validation, or command routing:
```json
{
  "type": "error",
  "message": "Reason the message was rejected"
}
```
