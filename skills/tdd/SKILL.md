---
name: tdd
description: >-
  Develop a feature or fix a bug test-first when the user requests TDD, red-green-refactor, or a regression test that reproduces a defect before the fix. For structural changes that preserve behavior, use refactoring.
---

# Tdd

1. **Red.** Express the new behavior or the defect as one focused test through the normal entry point. Assert an observable result. Run it and verify that it fails for the expected reason. If a credible automated test is impractical, explain the limitation and use the smallest reliable check available.
2. **Green.** Make the smallest change that satisfies the new behavior or fixes the reproduced cause. Run the focused check and relevant existing tests.
3. **Refactor.** With the tests passing, inspect the edited code for a concrete structural improvement. If structure needs to change, use the `refactoring` skill when available. With a standalone installation, make the improvement in a separate step while keeping the behavioral tests green.
4. Repeat for the next observable behavior. Keep the tests that would detect a regression and record the checks actually run.

Example: Reproduce a duplicate job with a retry test, confirm that it fails because two jobs are stored, and make the smallest fix that preserves the documented response. Improve structure once that test passes.
