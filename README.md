# PocketGamepad

PocketGamepad is a learning-focused project that aims to turn an Android phone into a wireless, Xbox-compatible controller for a Windows 11 PC.

The first implementation uses:
- An Android browser as the controller interface.
- HTML, CSS, and vanilla JavaScript for the mobile UI.
- A Python desktop application for the local server and input processing.
- WebSockets for real-time communication over a local network.
- A replaceable Windows virtual-gamepad backend (to be selected and validated before integration).

## Current status

**Planning / Milestone 0: documentation and technical validation.**

No application code has been implemented yet. The first coding milestone is the mobile controller interface only.

## Read these documents first

1. [`GEMINI.md`](GEMINI.md) — persistent instructions for Antigravity.
2. [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md) — purpose, scope, and product direction.
3. [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) — expected behavior and acceptance criteria.
4. [`docs/TECHNICAL_ARCHITECTURE.md`](docs/TECHNICAL_ARCHITECTURE.md) — intended component design and data flow.
5. [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md) — milestones and current status.
6. [`docs/AI_INSTRUCTIONS.md`](docs/AI_INSTRUCTIONS.md) — detailed collaboration rules.

## Important development principle

Build one milestone at a time. Do not implement networking, Windows integration, or virtual gamepad emulation during Milestone 1.

The project is intended to teach its developer how the software works. AI-generated code must be explained, reviewed, and tested rather than accepted blindly.

## Initial target

The first usable end-to-end version should:
1. Open the controller UI in Chrome on an Android phone.
2. Connect to the Windows laptop over the same local Wi-Fi network.
3. Send controller state to the Python desktop application.
4. Translate that state through a validated virtual-gamepad backend.
5. Be recognized by Windows and compatible games as an Xbox-style controller.

The virtual-gamepad backend is an explicit technical decision gate. Do not assume a particular driver or library is current, maintained, safe, or compatible without checking its current documentation and testing it on the target Windows 11 system.
