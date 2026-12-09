---
name: tdd
description: >-
  Develop a feature or fix a bug test-first when the user requests TDD, red-green-refactor, or a regression test that reproduces a defect before the fix. For structural changes that preserve behavior, use refactoring.
---

# Tdd

1. **Red.** Express the new behavior or the defect as one focused test through the normal entry point. Choose the smallest test scope that can expose the behavior. Assert an observable result with an expectation derived from the contract or a worked example. Add cases for distinct outcomes or meaningful failure paths. Skip duplicate checks and standalone tests of trivial getters and default or delegating `toString()` methods. Test any behavior or output format that callers depend on. Run it and verify that it fails for the expected reason. If a credible automated test is impractical, explain the limitation and use the smallest reliable check available.
2. **Green.** Make the smallest change that satisfies the new behavior or fixes the reproduced cause. Rerun the same test with the same inputs and expectations, then run relevant existing tests. If a failure exposes a defect in the implementation, fix the implementation. Change test inputs or expectations only to correct the test or reflect an intentional contract change, and explain why.
3. **Refactor.** With the tests passing, inspect the edited code for a concrete structural improvement. If structure needs to change, use the `refactoring` skill when available. With a standalone installation, make the improvement in a separate step while keeping the behavioral tests green.
4. Repeat for the next observable behavior. Keep the tests that would detect a regression and record the checks actually run.

Example: Submit the same job twice and assert that only one job exists after the retry. Confirm that the test observes two jobs before the fix and one after it, using the same requests and assertion. Improve structure once that test passes.
