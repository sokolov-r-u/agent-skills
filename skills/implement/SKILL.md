---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

## Supervised execution

Only when explicitly dispatched by an Agent Loop Supervisor, use the supplied frozen ticket, discussion, Agent Brief and linked spec instead of fetching them again. Follow the same implementation, testing and diff inspection steps below. Use the supplied Worker protocol for questions. Stop after staging and inspecting the intended changes and return verification evidence for centralized review. The Supervisor dispatches `code-review` and returns required findings for correction and re-verification. Commit only the approved tree on express authorization. Never publish. All other invocations follow the standalone workflow below.

If the user passes a ticket reference, fetch its body, comments, and linked spec from the issue tracker and state its title before starting. Use the latest agent brief from triage as the implementation specification when present. If the reference is ambiguous, ask.

Record the starting revision before making implementation changes. Call the Skill tool with [tdd](../tdd/SKILL.md) where possible, at pre-agreed seams.

For a structural change that must preserve behavior, run focused checks through the existing interfaces before editing and rerun the same checks afterward.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once implementation and checks are complete, inspect the task diff in the working tree.

Then call [code-review](../code-review/SKILL.md) for a full review. Pass the fixed point that covers the agreed work and the spec or tickets used for implementation.

Address confirmed findings that require changes and rerun affected checks. If review fixes were made, call code-review once more in follow-up mode. Pass the same fixed point, spec, and project standards, along with the findings and updated working-tree diff. Report any required findings that remain open.

By default, leave the reviewed changes in the working tree and report the task scope and verification results. For an explicitly requested PR, hand off to [pr](../pr/SKILL.md) with the task scope and verification results.
