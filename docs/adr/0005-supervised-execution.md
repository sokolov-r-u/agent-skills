# Extend existing engineering workflows through supervised execution

Copying `implement` into Agent Loop would give maintainers two versions of the same testing and review requirements. Workers will load the installed `implement` skill with a small role-specific protocol for supervised execution.

## Consequences

The shared workflow retains investigation, implementation, verification, independent review and fixes. In supervised mode the Worker returns control for decisions, review dispatch and commit authorization. Standalone execution keeps its existing defaults. Publication remains a separate user request.

Changes to shared instructions can affect both paths. Use the [skill dependency guide](../agents/skill-dependencies.md) to identify which handoffs to check when updating either side.
