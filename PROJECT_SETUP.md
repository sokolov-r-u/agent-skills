# Project setup for Agent Skills

After installing the skills, ask the agent to compare the checklist below with the instructions that apply to your project, such as `AGENTS.md` or `CLAUDE.md`. Ask it to identify gaps and use the project's actual commands and conventions when filling them in. Record shared rules once where the agent can find them.

## Design discussions

Use [grill-with-docs](skills/grill-with-docs/SKILL.md) to start a design discussion.
It invokes [grilling](skills/grilling/SKILL.md) and
[domain-modeling](skills/domain-modeling/SKILL.md), so install all three together.
For existing installations, revise instructions that require grilling for every
task. Reuse decisions from a prior discussion when handing work to [implement](skills/implement/SKILL.md).

## Test policy to copy

- Complete each bug fix with a regression test that covers the reported behavior. Add a focused test or extend an existing one. Reuse an existing test if it already reproduces the defect. When practical, confirm that the same test fails for the expected reason on the buggy code and passes with the fix. If a reliable automated test is impractical, document why and record the alternative check you ran.
- Diagnose a failing test against the intended contract. If it correctly describes that contract, fix the implementation and rerun it with the same inputs and expectations. Change a test's inputs or assertions only to correct a defect in the test or reflect an intentional contract change. Explain that change. Do not weaken, skip, or delete a valid check to make a fix pass.
- Test observable behavior through a normal entry point. Choose the smallest test scope that can catch the regression. Cover distinct outcomes and meaningful boundary or failure cases. Skip duplicate checks and standalone tests of trivial getters and default or delegating `toString()` methods. Test any business logic or output format that callers depend on. Set expected results independently of the production algorithm.

This policy applies to ordinary bug fixes too. Use `tdd` when you want the full red–green–refactor workflow.

## What to check in your project instructions

| Skill | Decisions and conventions to record where applicable |
| --- | --- |
| [Implement](skills/implement/SKILL.md) | Where specs and tickets live, what approval implementation requires, and which project checks to run. |
| [Code review](skills/code-review/SKILL.md) | Where coding standards live and what findings must be addressed before publication. |
| [Architecture](skills/architecture/SKILL.md) | Where design decisions and contracts live, who approves affected design decisions, and which compatibility or migration requirements apply. |
| [Debugging](skills/debugging/SKILL.md) | How to reproduce failures and find logs or test reports, and which checks confirm fixes. |
| [Grill with docs](skills/grill-with-docs/SKILL.md) | Where the glossary and architecture decisions live, and who resolves open decisions. |
| [Planning and task breakdown](skills/planning-and-task-breakdown/SKILL.md) | Where to record specs and plans, how acceptance is verified, and when to wait for approval before implementation. |
| [TDD](skills/tdd/SKILL.md) | The regression and test-quality rules above, where tests live, and commands for focused and broader checks. |
| [Refactoring](skills/refactoring/SKILL.md) | Which contracts and compatibility guarantees to preserve and which tests or commands establish the behavioral baseline. |
| [Git practices](skills/git-practices/SKILL.md) | Base branch, branch naming, commit conventions, push and PR rules, draft or ready status, and merge and worktree conventions. |

Put repository-specific details in the project instructions so the same skills can be used across repositories.
