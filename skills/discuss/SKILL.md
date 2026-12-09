---
name: discuss
description: Resolve material choices with the user and turn a proposed feature or behavior change into an agreed, verifiable specification. Use when unresolved requirements could change what gets built.
---

# Discuss

1. Read the issue and inspect the relevant code, tests, and existing specifications. Establish the current behavior and resolve questions the repository can answer.
2. For an existing capability, state which behavior will be added, changed, or removed and which affected guarantees must still hold. For a defect, describe how to reproduce it, the expected behavior, and relevant behavior that must remain valid. When the change affects public contracts, component boundaries, data, or rollout, use [`architecture`](../architecture/SKILL.md) to work through the design options before recommending one to the user.
3. **Ask the user to decide material questions.** If the intent is unclear, ask a focused question and explain what the answer would change. For a decision with several viable solutions, present the strongest options and their relevant trade-offs. Recommend one, explain why it fits the user's goal and constraints, and ask which option they prefer. Keep the decision open until the user confirms it.
4. Write observable acceptance criteria and identify the test or manual check that would confirm each one. Include a regression check for defects. Mark unresolved decisions so assumptions are visible before implementation.
5. Record the specification in the project's usual issue, task file, or conversation. Follow project and user instructions on when to start implementation. Use the available planning workflow if the agreed change needs ordered implementation steps.

Example: A reminder currently uses the account time zone. Ask whether reminders should follow later changes to the account time zone or stay at the local time set when they were created. Recommend following the account setting if reminders are meant to move with the user. After the user chooses, define a check that changes the account time zone after creating a reminder and verifies the resulting delivery time.
