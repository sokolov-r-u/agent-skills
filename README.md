# Agent Skills

A curated collection of Agent Skills for software engineering. The focus is on workflows that make reviews, debugging, and refactoring more reliable, with examples that show what each skill changes.

## Layout

Each skill lives in `skills/<skill-name>/` with a `SKILL.md` entry point. References, examples, and scripts belong alongside a skill only when they help someone use or evaluate it. The portable core follows the [Agent Skills specification](https://agentskills.io/specification); installation depends on the agent you use.

## Skills

| Skill | When to use it |
| --- | --- |
| [Implement](skills/implement/SKILL.md) | Build work from a spec or tickets and review the result. |
| [Code review](skills/code-review/SKILL.md) | Check spec and standards or verify review fixes. |
| [Architecture](skills/architecture/SKILL.md) | Design or change a domain model, component boundary, public contract, or persistence model. |
| [Debugging](skills/debugging/SKILL.md) | Reproduce an unexpected result and isolate its cause. |
| [Grill with docs](skills/grill-with-docs/SKILL.md) | Discuss a design using grilling and domain modeling. |
| [Grilling](skills/grilling/SKILL.md) | Resolve dependent decisions in rounds. |
| [Domain modeling](skills/domain-modeling/SKILL.md) | Clarify domain terms and record glossary entries and significant decisions. |
| [Planning and task breakdown](skills/planning-and-task-breakdown/SKILL.md) | Turn an agreed specification or design into ordered, verifiable milestones. |
| [TDD](skills/tdd/SKILL.md) | Add behavior or fix a bug through a test-first cycle. |
| [Refactoring](skills/refactoring/SKILL.md) | Improve code structure while preserving existing behavior. |
| [Git practices](skills/git-practices/SKILL.md) | Commit, publish a PR, or clean up a completed worktree. |

## Use these skills in your project

Install the skills using your agent's setup instructions. In a task, name the workflow you want, for example, “Use `tdd` to reproduce and fix this bug,” or “Use `planning-and-task-breakdown` to plan this change.”

Then ask the agent to check your project's `AGENTS.md` or `CLAUDE.md` against the [project setup guide](PROJECT_SETUP.md). It includes a test policy you can copy and a checklist of project decisions the skills rely on.

## How we evaluate skills

Start with a real, repeatable task. Prefer a small workflow with a clear trigger, boundaries, and a way to verify the result. For a first check, compare runs with and without the skill using the same model, task, and inputs. Document what got better, what did not, and what was not tested.

For a third-party skill, verify the upstream license at the exact revision before copying anything. Keep the required notices and record the source and local changes. See [AGENTS.md](AGENTS.md) for the import checklist.

## License

Original material in this repository is licensed under the [MIT License](LICENSE). Third-party material keeps its own applicable license and notices.
