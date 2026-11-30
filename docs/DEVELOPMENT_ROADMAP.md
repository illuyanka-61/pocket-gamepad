# Development Roadmap

## 1. Roadmap rules

- Complete milestones in order unless the user explicitly approves a change.
- Do not begin a later milestone just because it seems easy to add.
- A milestone or sub-phase is complete only when its acceptance criteria have been tested and its `.md` report has been saved inside `report/` (see `docs/AI_INSTRUCTIONS.md`).
- Keep the status below synchronized with actual verified progress and saved reports in `report/`.
- Estimates are approximate for a beginner learning while building; they are not deadlines.

## 2. Current status

**Current milestone:** Milestone 5 — Virtual gamepad backend investigation and integration (Phase A complete)  
**Status:** Selected HIDMaestro 2.x (UMDF2 x64 + Xbox 360 wired profile); driverless `desktop/gamepad/` adapter, `.NET 10` helper project, GUI status display, and automated tests implemented. Awaiting user approval for Phase B (.NET 10 SDK/runtime, `HIDMaestro.Core.dll`, and UMDF2 driver setup) before Windows `joy.cpl` verification.  
**Next authorized step:** Milestone 5 Phase B — User-approved build & driver installation (pending explicit approval)

## 3. Milestones

### Milestone 0 — Project setup and technical validation

**Goal:** Establish the repository and understand the specifications.

Tasks:
- Create the project folder.
- Add the documentation files.
- Open the folder as an Antigravity workspace.
- Confirm the agent has read `GEMINI.md` and the documents.
- Create a Git repository and initial commit if the user is ready.

Acceptance criteria:
- The documentation exists in the expected locations.
- The agent can summarize the project scope and current milestone.
- No application implementation has been started.

### Milestone 1 — Mobile controller interface

**Goal:** Build a functional controller UI that runs in Android Chrome. No networking or desktop code.

Technology:
- HTML
- CSS
- Vanilla JavaScript

Tasks:
1. Create a responsive landscape layout.
2. Add visual ABXY buttons.
3. Add a four-way D-pad.
4. Add LB/RB and LT/RT controls.
5. Add Start and Back buttons.
6. Add left and right virtual analog sticks.
7. Implement pointer/touch handling.
8. Support simultaneous touch on multiple controls.
9. Reset controls correctly on release/cancel.
10. Add a simple local debug display showing current control state.

Acceptance criteria:
- The page opens in Android Chrome.
- All required controls are visible in landscape orientation.
- Buttons show pressed and released states.
- Both sticks move continuously and return to center.
- Multiple controls can be operated simultaneously.
- No accidental scrolling or text selection occurs during use.
- The developer can explain the joystick coordinate calculation and pointer event lifecycle.

Explicitly forbidden in this milestone:
- Python.
- WebSockets.
- IP address discovery.
- QR code pairing.
- Windows integration.
- Virtual gamepad libraries or drivers.

Estimated effort: approximately 2–5 focused learning days.

### Milestone 2 — Python desktop receiver

**Goal:** Create a small Windows application that starts a local receiver and displays status.

Tasks:
1. Set up a Python virtual environment.
2. Create a minimal desktop status window or console receiver.
3. Choose a maintained WebSocket library after checking current documentation.
4. Start and stop the local server.
5. Display the server address and port.
6. Display connection status.

Acceptance criteria:
- The desktop application starts and stops cleanly.
- The server listens only as intended for local-network use.
- The desktop can report connection state.
- No virtual gamepad integration is added yet.

Estimated effort: approximately 2–4 learning days.

### Milestone 3 — Phone-to-laptop communication

**Goal:** Send test controller data from the phone to the desktop.

Tasks:
1. Define and document the JSON message schema and protocol version.
2. Add WebSocket connection code to the phone page.
3. Add a pairing PIN/session mechanism.
4. Send a test message.
5. Validate and display received messages on the desktop.
6. Add connection and error states to the phone UI.

Acceptance criteria:
- The phone can connect to the laptop on the same network.
- Unpaired clients cannot control the receiver.
- The desktop displays received test inputs.
- Malformed or out-of-range messages are rejected.
- The connection can close cleanly.

Estimated effort: approximately 2–5 learning days.

### Milestone 4 — Controller state and input processing

**Goal:** Send and interpret all controller controls reliably.

Tasks:
1. Define a canonical controller state object.
2. Send digital button states.
3. Send normalized stick values.
4. Send normalized trigger values.
5. Add dead-zone handling.
6. Add heartbeat/stale-connection detection.
7. Add neutral-state reset on disconnect.
8. Write unit tests for normalization and validation.

Acceptance criteria:
- Desktop debug state matches the phone controls.
- Stick values remain in range -1.0 to 1.0.
- Trigger values remain in range 0.0 to 1.0.
- Digital values are booleans.
- Disconnect resets every control to neutral.
- Tests pass.

Estimated effort: approximately 3–5 learning days.

### Milestone 5 — Virtual gamepad backend investigation and integration

**Goal:** Make Windows recognize the inputs as an Xbox-compatible virtual controller.

This milestone begins with research, not installation.

Tasks:
1. Research currently maintained Windows virtual gamepad backends.
2. Compare Windows 11 support, XInput compatibility, driver requirements, signing, installation privileges, licensing, and Python integration.
3. Present options and a recommendation to the user.
4. Wait for explicit user approval before installing any driver.
5. Define a backend adapter interface.
6. Implement the selected adapter.
7. Map buttons, D-pad, sticks, and triggers.
8. Implement a reliable neutral/reset operation.

Acceptance criteria:
- The selected backend is documented and approved.
- The virtual device appears in Windows' game-controller testing interface.
- Each control maps correctly.
- Reset/disconnect releases all controls.
- The networking layer does not depend directly on backend-specific APIs.

Estimated effort: approximately 3–7 learning days, potentially longer depending on driver compatibility.

### Milestone 6 — Real game testing and calibration

**Goal:** Verify that the controller works in a real compatible PC game.

Tasks:
1. Test in Windows' game-controller properties/testing utility.
2. Test with one game that supports Xbox/XInput controllers.
3. Verify all button mappings.
4. Tune joystick dead zones and sensitivity.
5. Verify trigger ranges.
6. Measure basic input/connection timing.
7. Document games or scenarios that do not work.

Acceptance criteria:
- A compatible game responds to all supported controls.
- No stuck inputs remain after disconnect.
- Calibration behavior is documented.
- Known limitations are recorded.

Estimated effort: approximately 2–4 learning days.

### Milestone 7 — Reliability and security

**Goal:** Make the application safer and more resilient.

Tasks:
1. Improve pairing and session expiration.
2. Add a clear emergency disconnect action.
3. Improve stale connection handling.
4. Add reconnect behavior.
5. Validate message size and rate.
6. Improve error messages and logs.
7. Review local network binding and firewall behavior.

Acceptance criteria:
- Unauthorized clients cannot send control input.
- Temporary network failure does not leave controls stuck.
- Reconnection is understandable and predictable.
- No public internet exposure is required.

Estimated effort: approximately 3–6 learning days.

### Milestone 8 — Polish and packaging

**Goal:** Make the project convenient to use and present.

Potential tasks:
- Save controller preferences.
- Add adjustable stick sensitivity and dead zones.
- Add multiple layouts.
- Add a QR code for opening the phone page.
- Make the phone interface installable as a PWA.
- Package the Windows application.
- Write setup, troubleshooting, architecture, and demo documentation.
- Add screenshots and a short demonstration video to the repository.

Acceptance criteria:
- A new user can follow the setup guide.
- The desktop application can be launched without manually running source files, if packaging is successful.
- The GitHub repository explains setup, architecture, testing, limitations, and supported features.

Estimated effort: approximately 4–8 learning days.

## 4. Future ideas — not part of the first release

Only consider these after the core controller is stable:
- USB connection mode.
- Bluetooth-based alternative after feasibility research.
- Gyroscope controls.
- Vibration/haptic feedback.
- Multiple controller clients.
- Per-game profiles.
- Customizable button placement.
- Advanced latency diagnostics.

## 5. Completion log

Update this table as work progresses.

| Milestone | Status | Notes |
|---|---|---|
| 0. Project setup and documentation | Complete | Documentation and specs established |
| 1. Mobile controller interface | Complete | UI, multi-touch, 1.5x button scaling verified |
| 2. Python desktop receiver | Complete | Python desktop foundation, GUI & console modes, clean lifecycle tested |
| 3. Phone-to-laptop communication | Complete | Verified on physical Android phone and Windows 11 laptop |
| 4. Input processing | Complete | Live controller_state protocol, validation/dead zones, desktop live display, and disconnect/timeout neutral reset verified on physical hardware |
| 5. Virtual gamepad backend | In progress (Phase A complete) | HIDMaestro 2.x UMDF2 backend adapter, `.NET 10` helper project, GUI integration, and driverless tests verified; awaiting Phase B user approval for `.NET 10`/driver install & `joy.cpl` check |
| 6. Real game testing | Not started | |
| 7. Reliability and security | Not started | |
| 8. Polish and packaging | Not started | |
