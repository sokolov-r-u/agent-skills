---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

## Supervised execution

When explicitly assigned work by an Agent Loop Controller or bootstrap Supervisor, use the supplied frozen ticket, discussion, Agent Brief and linked spec. Follow the supplied Worker protocol for questions and reports. Stop after staging and inspecting the intended changes and return verification evidence for centralized review. The Controller or Supervisor dispatches the reviewers and returns required findings for correction and re-verification. Commit only the approved tree on express authorization. Never publish. All other invocations follow the standalone workflow below.

## Standalone execution

Carry the task through implementation, verification, review, and delivery in the same run. A plan, a progress update, a completed phase, or an answer to a clarification is not a handoff. If the user's reply resolves a blocker and leaves the task active, acknowledge it briefly and take the next concrete action in the same turn. Do not end a turn by only promising a runnable next step.

Before returning a final response, check the agreed scope: if any required step is still runnable, do it. Pause only if the user requests it or the remaining work requires a decision, permission, or access you cannot obtain yourself. Finish any independent in-scope work first, then state the exact blocker and the smallest input needed to resume. Keep existing approval boundaries; do not launch Agent Loop to continue standalone work.

If the user passes a ticket reference, fetch its body, comments, and linked spec from the issue tracker and state its title before starting. Use the latest agent brief from triage as the implementation specification when present. If the reference is ambiguous, ask.

Before the first edit (including tests), use the task worktree selected by the user or create one with a task branch from the intended base and open it as the active workspace. If you cannot switch the user-visible workspace, instead create and check out the task branch in the current checkout only if it is clean. If it is dirty, leave it untouched and agree where the user will review the diff before editing. Announce the selected path and branch, record the starting revision there, then call [tdd](../tdd/SKILL.md) where possible, at pre-agreed seams.

For a structural change that must preserve behavior, run focused checks through the existing interfaces before editing and rerun the same checks afterward.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once implementation and checks are complete, inspect the task diff in the working tree.

Then call [code-review](../code-review/SKILL.md) for a full review. Pass the fixed point that covers the agreed work and the spec or tickets used for implementation.

Address confirmed findings that require changes and rerun affected checks. If review fixes were made, call code-review once more in follow-up mode. Pass the same fixed point, spec, and project standards, along with the findings and updated working-tree diff. Report any required findings that remain open.

By default, leave the reviewed changes in the working tree and report the task scope and verification results. For an explicitly requested PR, hand off to [pr](../pr/SKILL.md) with the worktree path, branch, task scope, and verification results.
