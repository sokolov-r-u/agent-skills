# Agent Skills

A curated collection of Agent Skills for software engineering. The focus is on workflows that make reviews, debugging, and refactoring more reliable, with examples that show what each skill changes.

## Layout

Each skill lives in `skills/<skill-name>/` with a `SKILL.md` entry point. References, examples, and scripts belong alongside a skill only when they help someone use or evaluate it. The portable core follows the [Agent Skills specification](https://agentskills.io/specification); installation depends on the agent you use.

## Skills

### Workflow commands you invoke

Use these commands to choose the next stage of work. An explicit request to publish a pull request can also start `pr`.

| Skill | When to use it |
| --- | --- |
| [`setup-matt-pocock-skills`](skills/setup-matt-pocock-skills/SKILL.md) | Configure the project's issue tracker, labels, and domain documentation. |
| [`grill-me`](skills/grill-me/SKILL.md) | Discuss a design, document decisions, and check the draft with an independent reviewer. |
| [`to-spec`](skills/to-spec/SKILL.md) | Turn agreed decisions into a specification and publish it to the configured tracker. |
| [`triage`](skills/triage/SKILL.md) | Review incoming issues, identify what needs attention, or prepare an issue for implementation. |
| [`to-tickets`](skills/to-tickets/SKILL.md) | Break a specification into independently verifiable tickets with dependencies. |
| [`implement`](skills/implement/SKILL.md) | Implement a specification or tickets, run checks, and review changes in the working tree. |
| [`agent-loop`](skills/agent-loop/SKILL.md) | Explicitly supervise sequential GitHub tasks on OpenCode. See [installation and limits](PROJECT_SETUP.md#agent-loop). |
| [`pr`](skills/pr/SKILL.md) | Push the current branch and create or update its pull request. |
| [`review-guide`](skills/review-guide/SKILL.md) | Get a prioritized reading guide for personally reviewing a pull request or local changes. |

### Skills the agent uses as needed

The agent can use these during a workflow. You can also request one directly for a specific task.

| Skill | When the agent uses it |
| --- | --- |
| [`grilling`](skills/grilling/SKILL.md) | Resolve dependent decisions in rounds during a design discussion. |
| [`domain-modeling`](skills/domain-modeling/SKILL.md) | Clarify domain terms and record glossary entries and significant decisions. |
| [`codebase-design`](skills/codebase-design/SKILL.md) | Design module interfaces and choose where to test their behavior. |
| [`tdd`](skills/tdd/SKILL.md) | Drive implementation with a test that fails for the expected reason and passes after the change. |
| [`code-review`](skills/code-review/SKILL.md) | Check changes against the specification and project standards, or verify review fixes. |
| [`debug`](skills/debug/SKILL.md) | Reproduce and isolate a hard bug or performance regression. |

## Use these skills in your project

Follow the [project setup guide](PROJECT_SETUP.md) to install and configure the collection in your repository.

For a change that needs discussion, start with `grill-me`, capture the result with `to-spec`, and use `to-tickets` if the work needs separate tickets. Run `implement` when the work is agreed and `pr` when you want to publish it.

## How we evaluate skills

Start with a real, repeatable task. Prefer a small workflow with a clear trigger, boundaries, and a way to verify the result. For a first check, compare runs with and without the skill using the same model, task, and inputs. Document what got better, what did not, and what was not tested.

For a third-party skill, verify the upstream license at the exact revision before copying anything. Keep the required notices and record the source and local changes. See [AGENTS.md](AGENTS.md) for the import checklist.

## License

Original material in this repository is licensed under the [MIT License](LICENSE). Third-party material keeps its own applicable license and notices.
