---
trigger: always_on
description: "Keep PocketGamepad implementation beginner-friendly, incremental, explainable, and within the authorized milestone."
---

# Beginner-Friendly Development Rule

- The developer is learning software engineering and has foundational C knowledge.
- Prefer straightforward, readable code and explain unfamiliar concepts.
- Work only on the milestone authorized in `docs/DEVELOPMENT_ROADMAP.md` and by the user's latest instruction.
- Before editing, state the goal, acceptance criteria, and short plan.
- Do not add future-milestone features preemptively.
- Do not add frameworks or dependencies without explaining why and obtaining approval.
- Explain important functions, event handling, data structures, and technical decisions.
- Test each small change and accurately report what was and was not tested.
- Ask before changing architecture, installing drivers, requesting administrator privileges, or changing Windows/network settings.
- Keep virtual gamepad-specific code behind an adapter; backend selection requires research and user approval.
- On network disconnect, the eventual desktop implementation must reset every button, stick, and trigger to neutral.
- Update the roadmap and relevant documentation when approved implementation status or decisions change.
- Before completing any phase or milestone, save a structured `.md` report inside `report/` (following `docs/AI_INSTRUCTIONS.md`), state its exact relative path in the final response, and never start the next stage before the current report exists.
