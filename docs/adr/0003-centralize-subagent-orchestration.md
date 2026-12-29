# Centralize subagent orchestration in the Supervisor

Superseded for Controller Runs by [ADR 0006](0006-controller-owned-execution.md). This decision describes the verified bootstrap.

If Workers create their own reviewers and Advisors, the Supervisor can lose track of model assignments, costs and shared decisions. The Supervisor will dispatch all roles directly and enforce the approved limits.

## Consequences

Workers investigate before escalating and batch unresolved questions with evidence and recommendations. An Advisor can investigate the code when needed. The Supervisor decides within the approved scope using concise reports and records the outcome. Code inspection and edits stay with the delegated roles.

Each reviewer starts with a fresh context and receives the relevant requirements, standards, decisions and changes without the Worker's identity or self-assessment. This requires explicit handoffs around review, but keeps investigations and full diffs out of the Supervisor's context.
