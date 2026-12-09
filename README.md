# Agent Skills

A curated collection of Agent Skills for software engineering. The focus is on workflows that make reviews, debugging, and refactoring more reliable, with examples that show what each skill changes.

## Status

This repository is at the setup stage. No skills are published yet. Skills will be added individually after review, not imported as a whole upstream collection.

## Layout

Each published skill will live in `skills/<skill-name>/` with a `SKILL.md` entry point. References, examples, and scripts belong alongside a skill only when they help someone use or evaluate it. The portable core follows the [Agent Skills specification](https://agentskills.io/specification); installation depends on the agent you use.

## How skills are selected

Start with a real, repeatable task. Prefer a small workflow with a clear trigger, boundaries, and a way to verify the result. For a first check, compare runs with and without the skill using the same model, task, and inputs. Document what got better, what did not, and what was not tested.

For a third-party skill, verify the upstream license at the exact revision before copying anything. Keep the required notices and record the source and local changes. See [AGENTS.md](AGENTS.md) for the import checklist.

## License

Original material in this repository is licensed under the [MIT License](LICENSE). Third-party material, if added, keeps its own applicable license and notices.
