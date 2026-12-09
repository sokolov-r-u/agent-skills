---
name: planning-and-task-breakdown
description: Turn an agreed specification or design into an ordered implementation plan with observable milestones, acceptance criteria, and verification. Use when implementation order or dependencies need working out. Straightforward fixes and work with a ready task list can use the existing plan.
---

# Planning and Task Breakdown

1. Read the specification or decision and inspect the relevant entry points, existing checks, and repository conventions. Identify the outcome, constraints, and prerequisites. If an unresolved choice would change the scope or implementation order, surface it as a decision and outline any work that can proceed independently.
2. Start with the smallest milestone that demonstrates a meaningful outcome through a normal entry point. Include the layers that outcome needs. Pull out a prerequisite when it unlocks multiple milestones or can be checked on its own. Order migrations and compatibility work so intermediate states remain usable where required.
3. For each milestone, state what becomes possible or what risk is resolved, the observable acceptance criteria, the check that establishes them, and any dependency that determines its order. Use project test commands when verified. Mark an unresolved check as such.
4. Check that the ordered milestones cover the agreed scope and that each can be verified before depending on it. Present the plan in the current conversation or use the project's established planning artifact when requested or required. Follow the user's instruction on whether implementation should begin.

## Example

The team has approved moving notification preferences to a new store while preserving existing settings. First, route one preference through the new store and verify that it survives a save and reload through the normal interface. Next, migrate existing settings and check that migrated users see the same preferences. Then switch the remaining preferences and verify their behavior before retiring the legacy path.
