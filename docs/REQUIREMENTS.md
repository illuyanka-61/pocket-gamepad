# Product Requirements

## 1. Requirement status

This document describes the intended first usable product. It does **not** authorize implementing every feature immediately. The development roadmap controls what may be built in each milestone.

Priority labels:
- **P0:** Required for the first usable release.
- **P1:** Important improvement after the basic end-to-end flow works.
- **P2:** Optional future enhancement.

## 2. Functional requirements

### 2.1 Controller interface

| ID | Priority | Requirement |
|---|---|---|
| UI-01 | P0 | Display a controller interface designed for Android landscape orientation. |
| UI-02 | P0 | Display left and right virtual analog sticks. |
| UI-03 | P0 | Display A, B, X, and Y buttons. |
| UI-04 | P0 | Display a four-direction D-pad. |
| UI-05 | P0 | Display LB and RB buttons. |
| UI-06 | P0 | Display LT and RT controls that can represent analog values from 0.0 to 1.0. |
| UI-07 | P0 | Display Start and Back/Menu buttons. |
| UI-08 | P1 | Display an Xbox/Guide button if supported by the selected backend. |
| UI-09 | P0 | Support simultaneous touch on multiple controls. |
| UI-10 | P0 | Prevent accidental page scrolling, text selection, and browser gestures while interacting with the controller. |
| UI-11 | P0 | Return a joystick to its center when the pointer/touch is released, cancelled, or leaves the active control. |
| UI-12 | P0 | Provide visible pressed states for buttons. |
| UI-13 | P1 | Adapt to common Android screen sizes while prioritizing landscape mode. |

### 2.2 Desktop application

| ID | Priority | Requirement |
|---|---|---|
| PC-01 | P0 | Start and stop a local desktop receiver. |
| PC-02 | P0 | Show the connection state. |
| PC-03 | P0 | Show the local address/port needed by the phone. |
| PC-04 | P1 | Offer a QR code to open the phone controller page. |
| PC-05 | P0 | Display the most recently received controller state for debugging. |
| PC-06 | P1 | Show basic latency or message timing diagnostics. |

### 2.3 Connection and communication

| ID | Priority | Requirement |
|---|---|---|
| NET-01 | P0 | Connect phone and laptop over the same local network using WebSockets. |
| NET-02 | P0 | Provide a clear connection success/failure state. |
| NET-03 | P0 | Authenticate the phone using a short-lived or session-based pairing secret/PIN before accepting control messages. |
| NET-04 | P0 | Validate message structure, types, ranges, and message size on the desktop. |
| NET-05 | P0 | Detect a lost/stale connection using heartbeat or timeout logic. |
| NET-06 | P0 | On disconnect or timeout, release all pressed buttons and reset sticks/triggers to neutral. |
| NET-07 | P0 | Do not expose the service to the public internet. |
| NET-08 | P1 | Reconnect cleanly after temporary Wi-Fi interruption. |

### 2.4 Controller input behavior

| ID | Priority | Requirement |
|---|---|---|
| IN-01 | P0 | Represent each digital button as pressed or released. |
| IN-02 | P0 | Represent each analog stick with normalized X and Y values in the range -1.0 to 1.0. |
| IN-03 | P0 | Represent each trigger with a normalized value in the range 0.0 to 1.0. |
| IN-04 | P0 | Clamp out-of-range values and reject malformed values. |
| IN-05 | P0 | Apply a configurable or documented stick dead zone before sending values to the virtual controller. |
| IN-06 | P0 | Ensure that releasing a control reliably sends its neutral/released state. |
| IN-07 | P0 | Avoid relying only on press events; the desktop should receive enough state information to recover from missed events. |

### 2.5 Virtual gamepad integration

| ID | Priority | Requirement |
|---|---|---|
| GP-01 | P0 | Implement virtual controller operations behind a replaceable backend/adapter interface. |
| GP-02 | P0 | Select a backend only after checking current maintenance status, Windows 11 compatibility, installation requirements, licensing, and API support. |
| GP-03 | P0 | Map the project's normalized controller state to the backend's supported Xbox-compatible controls. |
| GP-04 | P0 | Provide a safe neutral/reset operation. |
| GP-05 | P0 | Do not install drivers or request administrator access without explicit user approval. |
| GP-06 | P1 | Document known game and backend compatibility limitations. |

## 3. Controller mapping

Use a consistent internal controller model, independent of the chosen virtual-gamepad library.

### Digital controls

- `a`, `b`, `x`, `y`
- `dpad_up`, `dpad_down`, `dpad_left`, `dpad_right`
- `lb`, `rb`
- `start`, `back`
- `guide` (optional; backend-dependent)

Each digital control is a boolean.

### Analog controls

- `left_stick.x`, `left_stick.y`: floating-point values from -1.0 to 1.0.
- `right_stick.x`, `right_stick.y`: floating-point values from -1.0 to 1.0.
- `lt`, `rt`: floating-point values from 0.0 to 1.0.

Use one documented Y-axis convention throughout the application. Recommended internal convention: negative Y means up, positive Y means down. Convert only inside the backend adapter if the backend expects another convention.

## 4. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | The interface should feel responsive; measure latency rather than promising a fixed value. |
| NFR-02 | Code should be readable and understandable to a beginner. |
| NFR-03 | Use small modules with clear responsibilities. |
| NFR-04 | Keep third-party dependencies to a minimum. |
| NFR-05 | Handle invalid input and disconnects without leaving controls stuck. |
| NFR-06 | Keep the local server private to the local network and protected by pairing/authentication. |
| NFR-07 | Provide setup and troubleshooting instructions. |
| NFR-08 | Do not store user credentials or unnecessary personal data. |
| NFR-09 | Provide tests for input mapping, validation, and disconnect reset behavior. |

## 5. User experience requirements

- The phone controller should be used in landscape orientation.
- Controls should be large enough for thumb operation.
- Controls should have clear visual states.
- The user should be able to tell whether the phone is connected.
- A disconnect or server error should be visible.
- A clear emergency/disconnect action should be available.
- The desktop app should show whether the virtual controller backend is available and initialized.

## 6. Acceptance criteria for the first end-to-end release

The first end-to-end release is accepted only when all of the following are demonstrated:

1. Android Chrome loads the controller UI.
2. The phone and laptop connect over the same local network.
3. Pairing/authentication is required before control messages are accepted.
4. The desktop receives and displays all digital button states.
5. Both sticks produce correct normalized values and return to center on release.
6. Both triggers produce values across their expected ranges.
7. The virtual controller appears in Windows' game-controller testing interface.
8. A compatible game responds to the mapped buttons, sticks, and triggers.
9. A forced disconnect resets all controls to neutral.
10. The developer can explain how a touch event becomes a virtual gamepad input.
