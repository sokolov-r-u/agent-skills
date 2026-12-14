---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

If the user passes a ticket reference, fetch its body, comments, and linked spec from the issue tracker and state its title before starting. Use the latest agent brief from triage as the implementation specification when present. If the reference is ambiguous, ask.

Record the starting revision before making implementation changes. Call the Skill tool with [tdd](../tdd/SKILL.md) where possible, at pre-agreed seams.

For a structural change that must preserve behavior, run focused checks through the existing interfaces before editing and rerun the same checks afterward.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once implementation and checks are complete, inspect the diff and commit the files for this task to the current branch. Group independently verifiable changes into coherent commits that describe the change and its verification.

Then call [code-review](../code-review/SKILL.md) for a full review. Pass the fixed point that covers the agreed work and the spec or tickets used for implementation.

Address confirmed findings that require changes, rerun affected checks, and commit the fixes on top. If review fixes were made, call code-review once more in follow-up mode. Pass the same fixed point, spec, and project standards, along with the findings and updated revision. Report any required findings that remain open.

Finish with the local commits and verification results. For an explicitly requested PR, hand off to [pr](../pr/SKILL.md).
