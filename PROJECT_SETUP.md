# Use Agent Skills in a project

Work from the repository that will use the skills. The collection is the installation source. The target repository owns its tracker, documentation, and working rules.

1. Install the collection using your agent's skill installation instructions. Keep each skill directory intact, including its templates and references.
2. In the target repository, run [`setup-matt-pocock-skills`](skills/setup-matt-pocock-skills/SKILL.md) and review its proposed settings. It records the target project's issue tracker and domain documentation layout.
3. In the project's `AGENTS.md` or `CLAUDE.md`, record project-specific rules the agent needs. Include required skills, verification commands, approval requirements, and PR conventions where applicable.

## Required skills

For each skill the project requires, record its exact name, trigger, and installed `SKILL.md` path. Use repository-relative paths for checked-in skills. For example, if the project installs `tdd` under `.agents/skills`:

> Before changing JVM behavior, read `tdd` at `.agents/skills/tdd/SKILL.md`.

When a project rule or explicit user request requires a skill, open that exact skill before starting the affected work. If it is unavailable, report the skill name, expected path or source, and any known error. Pause the affected work and ask for instructions. If no required skill applies, continue normally.

## Optional test policy

For a bug fix, capture the reported behavior in a focused regression test through a normal entry point. Confirm it fails for the expected reason before the fix when practical, then rerun the same check afterward. If automation is impractical, record the alternative check. Derive expectations from the contract and preserve valid checks when fixing the implementation.
