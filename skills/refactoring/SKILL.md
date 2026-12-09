---
name: refactoring
description: >-
  Simplify existing code while preserving observable behavior. Use for requests to reduce structural complexity, consolidate shared business rules, or perform the refactor phase of TDD.
---

# Refactoring

1. Identify the contracts affected by the structural change. Establish a passing baseline through normal entry points and add a characterization test when an important behavior lacks coverage.
2. Make one small structural change at a time. Consolidate duplicate code when it expresses the same decision and should evolve together. Preserve callers, side effects, and error behavior. Rerun the focused checks after each step.
3. Use tools available for the project's language and test runner when added evidence warrants the cost. Crapper can flag complex or weakly covered functions, Dryer can flag structural similarity, and Mutator can check whether targeted tests detect injected changes. Review findings in context, including equivalent mutants. Keep metric-driven changes within the task's scope.
4. Report which behavior was checked and any meaningful coverage gaps.

Example: Two handlers independently apply the same retry limit. Establish coverage for the limit and the failure response, then extract the common decision while preserving each handler's side effects.
