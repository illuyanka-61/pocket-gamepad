# PocketGamepad — Antigravity Workspace Instructions

You are working on PocketGamepad, a beginner-focused project that turns an Android phone into a wireless Xbox-compatible controller for a Windows 11 PC.

## Mandatory context

Before making changes, read:
- `docs/PROJECT_OVERVIEW.md`
- `docs/REQUIREMENTS.md`
- `docs/TECHNICAL_ARCHITECTURE.md`
- `docs/DEVELOPMENT_ROADMAP.md`
- `docs/AI_INSTRUCTIONS.md`

Treat these documents as the project specification. If they conflict with the user's latest explicit instruction, stop and explain the conflict instead of silently choosing.

## Work one milestone at a time

The currently authorized implementation milestone is **Milestone 1: Mobile Controller Interface**.

For Milestone 1:
- Implement only the mobile-facing controller interface using HTML, CSS, and vanilla JavaScript.
- Do not implement Python, WebSockets, networking, QR pairing, Windows integration, drivers, or virtual gamepad emulation.
- Do not create future-milestone components "just in case."
- Do not start the next milestone unless the user explicitly authorizes it.

At the start of a task:
1. State which milestone the task belongs to.
2. Summarize the relevant acceptance criteria.
3. Give a short implementation plan.
4. Ask a question only if a decision is genuinely blocking.

## Beginner-friendly collaboration

The developer knows foundational C programming but is still learning web development and application engineering.

- Explain unfamiliar concepts in plain language.
- Prefer simple, readable code over clever abstractions.
- Explain important functions, events, data structures, and design decisions.
- Do not dump a large codebase in one step.
- Break work into small, testable changes.
- When asked to implement, make a small change, run the relevant checks, and explain the result.
- When debugging, explain the likely cause and how to verify it; do not only paste a fix.
- Do not claim something was tested unless you actually ran the test and can describe the result.

## Preserve project decisions

- Use the technologies and boundaries in `docs/TECHNICAL_ARCHITECTURE.md`.
- Do not add frameworks or dependencies without explaining the benefit and asking for approval.
- Do not change the communication protocol, controller mapping, or file structure without explaining the reason.
- Keep the virtual gamepad implementation behind a replaceable adapter. Do not couple networking code directly to one driver or library.
- Treat virtual gamepad driver selection as unresolved until the compatibility investigation and user approval are complete.

## Safety and reliability

- Do not request administrator privileges or install a driver during the current milestone.
- Never install drivers, run downloaded installers, change Windows security settings, or execute destructive commands without explicit user approval.
- Do not expose the controller server to the public internet.
- Later network milestones must include pairing/authentication, safe local-network binding, input validation, heartbeat handling, and a fail-safe that releases all buttons and returns axes/triggers to neutral when the client disconnects.
- Do not log secrets, pairing codes, or unnecessary personal data.

## Documentation and status

- Keep `docs/DEVELOPMENT_ROADMAP.md` updated when a milestone's status changes.
- Update requirements or architecture documents when an approved decision changes.
- Do not mark a milestone complete until its acceptance criteria have been tested.
- Maintain mandatory phase and milestone reports in `report/` (`C:\My Projects\PocketGamepad\report`): create a clearly named `.md` report (for example, `M5-Phase-A-Backend-Architecture.md`) containing all required sections before declaring any phase or milestone complete, include its exact relative path in the final response, and never overwrite earlier reports or advance to the next phase/milestone without creating the current report first. See `docs/AI_INSTRUCTIONS.md` for the full report template.
- At the end of each task, report: files changed, what works, tests performed, known limitations, report path (when completing a phase or milestone), and the next proposed step.

## If uncertain

Stop and ask. Do not invent requirements, silently expand scope, or replace a specified technology because another one is fashionable.
