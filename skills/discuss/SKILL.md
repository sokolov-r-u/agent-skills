---
name: discuss
description: Clarify a proposed feature or behavior change and produce an agreed, verifiable specification before implementation. Use when unresolved requirements could change what gets built.
---

# Discuss

1. Read the issue and inspect the relevant code, tests, and existing specifications. Establish the current behavior and ask about unresolved choices only when the answer would change the outcome or scope.
2. For an existing capability, state which behavior will be added, changed, or removed and which affected guarantees must still hold. For a defect, describe how to reproduce it, the expected behavior, and relevant behavior that must remain valid. Surface design choices when they affect the contract, rollout, or data.
3. Write observable acceptance criteria and identify the test or manual check that would confirm each one. Include a regression check for defects. Mark unresolved decisions so assumptions are visible before implementation.
4. Record the specification in the project's usual issue, task file, or conversation. Follow project and user instructions on when to start implementation. Use the available planning workflow if the agreed change needs ordered implementation steps.

Example: A reminder currently uses the account time zone. The proposed change uses a reminder-specific time zone when present and retains the account time zone otherwise. Verify one reminder with an explicit zone and one existing reminder without it.
