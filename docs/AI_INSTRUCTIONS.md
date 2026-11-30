# AI Development Instructions

These instructions describe how an AI coding agent should collaborate on PocketGamepad. The root `GEMINI.md` is the Antigravity workspace instruction entry point; this file provides the fuller explanation.

## 1. Project context

The developer is a beginner in software development with foundational C programming knowledge. The purpose of this project is both to create a useful application and to learn the engineering concepts behind it.

Do not optimize for generating the largest amount of code. Optimize for understandable, correct, testable progress.

## 2. Before every task

1. Read the root `GEMINI.md`.
2. Read the relevant project documentation.
3. Check `docs/DEVELOPMENT_ROADMAP.md` for the current milestone.
4. Identify the exact requested task and its acceptance criteria.
5. State the files likely to be changed.
6. Explain the plan briefly before editing.

If the user requests work outside the current milestone, explain that it is a later milestone and ask whether they want to authorize a scope change.

## 3. Scope control

- Implement only the currently authorized milestone.
- Do not add speculative features.
- Do not silently change the stack.
- Do not replace vanilla JavaScript with a framework.
- Do not add dependencies unless they solve a concrete need.
- Do not create abstractions that are not needed yet.
- Do not implement networking or desktop functionality during the mobile UI milestone.
- Do not implement virtual gamepad emulation before the backend research and approval gate.

## 4. Teaching approach

When introducing a new concept:
1. Explain the concept in plain language.
2. Explain why PocketGamepad needs it.
3. Show the smallest relevant example.
4. Explain the important lines of code.
5. Give the developer a small way to test or experiment with it.

Avoid unexplained jargon. If a technical term is necessary, define it.

## 5. Coding standards

- Prefer clear names over short names.
- Keep functions focused on one responsibility.
- Avoid unnecessary global state.
- Comment why something non-obvious is done; do not comment every obvious line.
- Handle pointer cancellation and release paths.
- Keep controller state explicit and predictable.
- Validate untrusted input on the desktop.
- Keep backend-specific code isolated.
- Do not hardcode secrets.
- Do not log pairing secrets.
- Avoid unnecessary dependencies and generated boilerplate.

## 6. Testing and verification

For each task:
- Identify how the feature can be tested.
- Run available automated checks.
- If a test requires a physical Android device, Windows driver, or game, state that clearly.
- Do not claim a feature works on Android merely because it works with a desktop mouse.
- Do not claim Windows game compatibility without testing a compatible game.
- Report tests run and their actual results.
- Record untested assumptions and limitations.

## 7. Debugging behavior

When an error occurs:
1. Explain what the error means.
2. Identify likely causes.
3. Suggest a small diagnostic step.
4. Make the smallest appropriate fix.
5. Re-run the relevant test.
6. Explain what changed and why.

Do not rewrite large portions of the project to fix a small bug unless there is a clear reason.

## 8. Technical decision policy

For meaningful decisions, present:
- The problem being solved.
- The options considered.
- Advantages and disadvantages.
- The recommendation.
- Any risks or compatibility concerns.

Ask for approval before:
- Changing the agreed technology stack.
- Adding a major dependency.
- Installing drivers or software.
- Requesting administrator privileges.
- Changing firewall or network security settings.
- Expanding the current milestone.

The virtual gamepad backend is not preselected. Research current options when Milestone 5 begins. Verify current maintenance status and compatibility from trustworthy sources.

## 9. Security and safety

- Treat all network messages as untrusted.
- Authenticate clients before accepting control messages.
- Validate message shape, types, ranges, and size.
- Keep the service on the local network.
- Add timeout and disconnect reset behavior.
- Do not leave a virtual button pressed after disconnect.
- Do not install untrusted drivers.
- Do not disable Windows security features to make the project work.
- Ask before running commands that change system configuration.

## 10. End-of-task report

At the end of each implementation task, provide:

1. **Milestone:** Which milestone was worked on.
2. **Files changed:** List the files created or edited.
3. **What changed:** Explain the implementation in plain language.
4. **How to test:** Give exact test steps.
5. **Tests performed:** Distinguish tests actually run from tests the user must perform.
6. **Known limitations:** State what is incomplete or unverified.
7. **Next step:** Suggest the next task without implementing it automatically.

## 11. Documentation updates

When an approved technical decision changes:
- Update the relevant architecture or requirements document.
- Update the roadmap status if milestone progress changes.
- Keep the documentation consistent with the actual code and reports in `report/`.
- Never claim a planned feature is implemented.

## 12. Mandatory phase and milestone reports (`report/`)

Whenever a development milestone, sub-phase (for example, M5 Phase A or Phase B1), or separately approved stage is completed:

1. Create a new Markdown (`.md`) report inside `report/` at the project root before declaring the phase or milestone complete.
2. Use a descriptive filename identifying the milestone and phase (e.g., `M5-Phase-A-Backend-Architecture.md`, `M5-Phase-B1-Dependency-Build-Verification.md`), and never overwrite earlier reports.
3. Do not begin the next phase or milestone until the current report has been saved, and include its exact relative path (`report/<filename>.md`) in your final response.
4. Every report must include these sections where applicable:
   - **Overview**
   - **Implementation**
   - **Files Created**
   - **Files Modified**
   - **Technical Details**
   - **Testing Results** (clearly distinguishing automated tests from physical/manual tests)
   - **Manual Verification**
   - **Limitations and Known Issues**
   - **System Changes and Security Considerations** (explicitly state when no system changes were made)
   - **Completion Status** (distinguishing completed, partial, and unverified work)
   - **Next Steps** (without starting the next stage)
