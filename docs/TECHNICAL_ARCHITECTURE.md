# Technical Architecture

## 1. Architecture status

This is the intended architecture, not a claim that these components have already been implemented.

The initial design is deliberately simple: one browser client, one Windows desktop receiver, one WebSocket connection, and one virtual-gamepad adapter.

## 2. High-level components

```text
+-----------------------------------+
| Android phone                     |
|                                   |
| Chrome browser                    |
|  - HTML controller layout         |
|  - CSS responsive/landscape UI    |
|  - JavaScript touch/pointer input |
|  - Controller state model         |
+----------------+------------------+
                 |
                 | WebSocket over local Wi-Fi
                 | authenticated session
                 v
+-----------------------------------+
| Windows 11 laptop                 |
|                                   |
| Python desktop application        |
|  - Local server                   |
|  - Pairing/session validation     |
|  - Message validation             |
|  - Controller state model         |
|  - Input processing               |
|  - Safe disconnect handling       |
|  - Virtual gamepad adapter        |
+----------------+------------------+
                 |
                 | backend-specific API
                 v
+-----------------------------------+
| Windows virtual gamepad backend  |
| Xbox-compatible virtual device   |
+----------------+------------------+
                 |
                 v
             PC game
```

## 3. Technology direction

### Phone interface

- HTML for structure.
- CSS for layout and visual states.
- Vanilla JavaScript for pointer/touch handling and state updates.
- Android Chrome as the initial runtime.
- Use Pointer Events where practical, with pointer capture and careful handling of `pointerup`, `pointercancel`, and lost capture.
- Test simultaneous contacts on a physical Android device. Do not assume desktop mouse testing proves multi-touch works.

### Desktop receiver

- Python for the Windows application.
- Tkinter may be used for a minimal desktop status window.
- A Python WebSocket server library may be selected when Milestone 2 begins. Check current documentation and choose one maintained, beginner-appropriate dependency.
- Keep networking, input processing, UI, and gamepad backend code separate.

### Communication

- WebSocket over the local network.
- JSON messages initially, because they are easy to inspect and debug.
- Do not optimize the message format prematurely.

### Virtual gamepad

- Define an internal `GamepadBackend` interface.
- The rest of the application should call generic operations such as initialize, update_state, reset, and close.
- Put all library/driver-specific code inside the adapter implementation.
- Do not select a specific driver or package until its current maintenance status, Windows 11 compatibility, licensing, installation process, and API are checked.
- Do not assume a retired or archived driver is a safe long-term dependency.
- Do not write a custom kernel driver.

## 4. Suggested project structure

Create files only when the relevant milestone begins. Do not create empty future modules prematurely.

```text
PocketGamepad/
├── GEMINI.md
├── README.md
├── docs/
│   ├── PROJECT_OVERVIEW.md
│   ├── REQUIREMENTS.md
│   ├── TECHNICAL_ARCHITECTURE.md
│   ├── DEVELOPMENT_ROADMAP.md
│   └── AI_INSTRUCTIONS.md
├── mobile/
│   ├── index.html
│   ├── style.css
│   └── js/
│       ├── controller.js
│       └── controls.js
├── desktop/
│   ├── main.py
│   ├── server.py
│   ├── connection.py
│   ├── input_processor.py
│   ├── controller_state.py
│   └── gamepad/
│       ├── backend_interface.py
│       └── selected_backend.py
├── tests/
│   ├── test_controller_state.py
│   ├── test_input_validation.py
│   └── test_disconnect_reset.py
└── requirements.txt
```

This is a target structure, not a requirement to create every file at the beginning. The agent may propose a simpler structure if it explains why and receives approval.

## 5. Controller state model

Keep one canonical internal state model.

Example conceptual state:

```json
{
  "buttons": {
    "a": false,
    "b": false,
    "x": false,
    "y": false,
    "lb": false,
    "rb": false,
    "start": false,
    "back": false,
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

This is an illustrative data model. The actual wire protocol should be documented and versioned before networking is implemented.

Rules:
- Stick values are clamped to -1.0 through 1.0.
- Trigger values are clamped to 0.0 through 1.0.
- Digital controls are booleans.
- Neutral state means every button is false, both sticks are `(0.0, 0.0)`, and both triggers are `0.0`.
- Reject wrong types, missing required fields, unexpected oversized messages, and invalid values.
- Consider sending complete state snapshots at a modest fixed rate or on state change plus periodic refresh. Choose and measure the simplest reliable approach; do not assume every individual event will arrive.

## 6. Input lifecycle and fail-safe

A critical failure mode is a stuck virtual button if the phone disconnects while the button is held.

The desktop receiver must:
1. Track the last valid client message/heartbeat.
2. Detect a closed connection or stale client timeout.
3. Immediately send a neutral controller state to the backend.
4. Release every digital button.
5. Center both sticks.
6. Set both triggers to zero.
7. Show a disconnected status.

The phone UI should also clear its local pressed states on pointer cancellation and page visibility/lifecycle changes where possible.

## 7. Network and security boundaries

- Bind only to the intended local network interface or otherwise restrict access to the local network. Do not expose the service to the public internet.
- Use a pairing PIN or random session secret.
- Do not accept controller messages before successful pairing.
- Validate every message on the desktop, even if the phone UI already validates it.
- Limit message size and reject malformed JSON.
- Do not put a permanent secret in public source code.
- Explain Windows Firewall prompts and ask the user before changing firewall settings.
- Do not assume a phone hotspot allows clients to communicate with one another; test it.

## 8. Latency and performance

Measure end-to-end behavior instead of promising a particular latency.

Potential contributors:
- Touch sampling and browser event scheduling.
- JavaScript state updates.
- Wi-Fi transmission and jitter.
- Python server scheduling.
- Virtual gamepad update frequency.
- Game input polling.

For the first version:
- Prefer correctness and reliable release behavior over premature optimization.
- Record timestamps or simple round-trip diagnostics where useful.
- Avoid sending excessive redundant messages.
- Keep the UI responsive even if the desktop is temporarily disconnected.

## 9. Backend decision gate

Before implementing virtual controller support, research current options and compare:
- Is the project actively maintained?
- Does it support Windows 11?
- Does it provide Xbox/XInput-compatible virtual devices?
- Does it require a driver?
- Does installation require administrator rights?
- Is the driver signed and distributed through a trustworthy source?
- What are the licensing terms?
- Does the Python API work with the selected backend?
- Can the backend be removed cleanly?

Present the comparison and recommendation to the user. Do not install anything until the user approves the selected option.

## 10. Testing strategy

- Unit-test state normalization and input validation.
- Test joystick calculations independently of the UI.
- Test multi-touch on a real Android device.
- Test connection and disconnect behavior.
- Test that disconnect resets the backend to neutral.
- Test the virtual device in Windows' game-controller properties/testing interface.
- Test at least one game known to support Xbox/XInput controllers.
- Record device, Windows version, backend version, and observed limitations.
