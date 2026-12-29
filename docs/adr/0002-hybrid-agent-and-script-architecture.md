# Use a hybrid agent and deterministic script architecture

Superseded for Controller Runs by [ADR 0006](0006-controller-owned-execution.md). This decision describes the verified bootstrap.

Deciding whether a review finding matters requires judgment, while checking review status and remaining attempts requires repeatable rules. The Supervisor will delegate through the host environment and use a Python 3 command-line interface for state transitions, dependency checks, limits, locking and routine Git operations.

## Consequences

The interface will return structured results and reject invalid transitions. Only the Supervisor will write run state through this interface.

This adds a Python prerequisite to Agent Loop. Using the standard library keeps installation independent of a package manager. Leaving model calls to the host avoids a second provider integration, but a stopped host requires an explicit resume.
