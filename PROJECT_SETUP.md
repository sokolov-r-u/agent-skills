# Project setup for Agent Skills

After installing the skills, ask the agent to compare the checklist below with the instructions that apply to your project, such as `AGENTS.md` or `CLAUDE.md`. Ask it to identify gaps and use the project's actual commands and conventions when filling them in. Record shared rules once where the agent can find them.

## Required-skill access rule to copy

Add this rule to your project's `AGENTS.md` (or `CLAUDE.md`) as part of installing the skills:

```md
If you cannot locate, access, or read the `SKILL.md` of any skill required for the current task, stop immediately. Tell the maintainer which skill is unavailable and why (or say the cause is unknown), then wait for instructions. Do not continue without the required skill or substitute another one without approval.
```

List which skills are required for common tasks so agents can detect missing skills before proceeding. An unavailable optional skill does not block unrelated work.

## Project work entry point

In the project's agent instructions, direct agents to start project tasks with `grilling`.
A clear task can pass through without an interview. When starting from `agent-loop`,
it invokes `grilling` if the task has not passed through it or an open decision needs
the user's input. Reuse an agreed outcome when handing off to `agent-loop`.

For an existing installation, replace the `discuss` skill registration or symlink
with `grilling` and update project instructions and setup commands that name it.

## Test policy to copy

- Complete each bug fix with a regression test that covers the reported behavior. Add a focused test or extend an existing one. Reuse an existing test if it already reproduces the defect. When practical, confirm that the same test fails for the expected reason on the buggy code and passes with the fix. If a reliable automated test is impractical, document why and record the alternative check you ran.
- Diagnose a failing test against the intended contract. If it correctly describes that contract, fix the implementation and rerun it with the same inputs and expectations. Change a test's inputs or assertions only to correct a defect in the test or reflect an intentional contract change. Explain that change. Do not weaken, skip, or delete a valid check to make a fix pass.
- Test observable behavior through a normal entry point. Choose the smallest test scope that can catch the regression. Cover distinct outcomes and meaningful boundary or failure cases. Skip duplicate checks and standalone tests of trivial getters and default or delegating `toString()` methods. Test any business logic or output format that callers depend on. Set expected results independently of the production algorithm.

This policy applies to ordinary bug fixes too. Use `tdd` when you want the full red–green–refactor workflow.

## What to check in your project instructions

| Skill | Decisions and conventions to record where applicable |
| --- | --- |
| [Agent loop](skills/agent-loop/SKILL.md) | When implementation needs plan approval, where plans and decisions live, required checks and review, and when PR publication is authorized. |
| [Architecture](skills/architecture/SKILL.md) | Where design decisions and contracts live, who approves affected design decisions, and which compatibility or migration requirements apply. |
| [Debugging](skills/debugging/SKILL.md) | How to reproduce failures and find logs or test reports, and which checks confirm fixes. |
| [Grilling](skills/grilling/SKILL.md) | Where specifications live, how to record changes to existing behavior, and who resolves open decisions. |
| [Planning and task breakdown](skills/planning-and-task-breakdown/SKILL.md) | Where to record specs and plans, how acceptance is verified, and when to wait for approval before implementation. |
| [TDD](skills/tdd/SKILL.md) | The regression and test-quality rules above, where tests live, and commands for focused and broader checks. |
| [Refactoring](skills/refactoring/SKILL.md) | Which contracts and compatibility guarantees to preserve and which tests or commands establish the behavioral baseline. |
| [Git practices](skills/git-practices/SKILL.md) | Base branch, branch naming, commit conventions, push and PR rules, draft or ready status, and merge and worktree conventions. |

Put repository-specific details in the project instructions so the same skills can be used across repositories.
