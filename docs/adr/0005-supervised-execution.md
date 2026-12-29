# Extend existing engineering workflows through supervised execution

Copying `implement` into Agent Loop would give maintainers two versions of the same testing and review requirements. Workers will load the installed `implement` skill with a small role-specific protocol for supervised execution.

## Consequences

The shared workflow retains investigation, implementation, verification, independent review and fixes. In supervised mode the Worker returns control for decisions, review dispatch and commit authorization. Standalone execution keeps its existing defaults. Publication remains a separate user request.

Changes to shared instructions can affect both paths. Use the [skill dependency guide](../agents/skill-dependencies.md) to identify which handoffs to check when updating either side.

[ADR 0006](0006-controller-owned-execution.md) assigns dispatch and commit authorization to the Controller in the candidate workflow. The Bootstrap Supervisor retains both responsibilities in a separately installed bootstrap. The shared implementation, TDD and review requirements apply in both workflows.
