---
name: agent-loop
description: Drive a multi-step implementation from task clarification and planning through testing, independent review when useful, and pull request publication. Use when asked to take a substantial change through a PR or to run agent-loop. For an isolated planning, coding, or review request, use the workflow for that phase.
---

# Agent Loop

## Plan and implement

1. Read the task and project instructions. Resolve routine questions from the repository. If open questions could change the expected behavior, scope, or acceptance criteria, use [`discuss`](../discuss/SKILL.md) when available to settle them before planning the affected work. If it is unavailable, clarify those questions directly. Once the outcome is clear, determine the acceptance criteria and applicable architecture or publication decisions. Use the available planning workflow, such as `planning-and-task-breakdown`, when implementation order or dependencies need working out. Follow the project and user instructions for plan approval before starting implementation.
2. Implement successive verifiable slices in one conversation by default. Use project-supported practices, such as TDD or behavior-preserving refactoring, where applicable. Delegate independent implementation slices only when authorized and when their boundaries and verification are clear enough to justify the coordination cost.
3. Track the plan, progress, and decisions in the places and formats specified by the project. Without project conventions, keep them in the conversation. Record significant decisions made with the user and distinguish them from autonomous decisions of high importance (contracts, data, security, migration, or rollback) or medium importance (implementation structure or material verification choices). Skip routine choices. Treat undecided issues as open questions.

## Verify and resolve findings

1. Run relevant project tests and checks. Review the final diff against the target branch. For substantial changes, prefer an independent reviewer when delegation is authorized and available. Give that reviewer the task, acceptance criteria, exact diff, and relevant contracts. Let the reviewer inspect related code as needed.
2. Otherwise use the current agent's dedicated reviewer, an available review tool or skill, or a fresh review pass in the same conversation. Codex and Claude Code review commands are examples. If the change could affect security, perform a dedicated security pass with the available tooling or inspect the affected trust boundaries and failure paths directly.
3. Treat a confirmed defect, regression, unmet acceptance criterion, or material security or data risk as requiring resolution. Require each finding to identify the relevant code or behavior and its consequence. Optional improvements can be deferred with a reason. Escalate scope or design decisions that need the user's input.
4. Start with one full review and allow up to two fix rounds with focused rechecks on the latest diff. Rerun affected tests after fixes. If a fix changes the design or scope materially, use a full review for that round. Revisit disputed findings when there is new evidence. Stop automatic remediation once required findings are resolved or the round limit is reached.

## Hand off for publication

- Use the available Git publishing workflow, such as `git-practices`. Request a ready-for-review PR when required checks pass and required findings are resolved. Request a draft when required findings remain after the review limit or mandatory verification remains incomplete. Honor the user's publication instructions and project rules.
- Pass verification results and any unresolved required findings to the publisher. For each unresolved finding, provide the current diff location or a precise file reference, the consequence, and the remaining fix or decision. Keep the corresponding PR discussion open until the fix is verified.
- Report the PR link and status in the conversation. For a draft, state the count of unresolved required findings and what the user needs to review or decide. Summarize significant decisions in the handoff and point to project records when they exist.

Example: A migration passes its tests but review finds one old-data case that still fails after two fix rounds. Publish as a draft if publication is allowed, leave an open comment on the migration code, and tell the user which case remains and what decision is needed.
