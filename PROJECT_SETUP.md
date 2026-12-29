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

## Agent Loop

For the first sequential release, install a **copy** of `agent-loop`, `implement`, `tdd` and `code-review` as sibling skill directories outside the working checkout. Pin the entire set for the Run. Avoid symlinks into the development checkout and shadowing project-local skills. Upgrade only between Runs. Confirm the host can use the installed instructions by absolute path.

Use OpenCode with fresh model-selectable subagents on a POSIX host, Python 3.10+, Git and authenticated GitHub CLI with issue parent and dependency fields. Follow the [diagnostic and execution contract](skills/agent-loop/references/cli.md). Configure project verification commands and explicitly adopt [local dependency satisfaction](docs/adr/0001-separate-tracker-and-execution-state.md) before relying on open internal blockers.

Start with a clean checkout: `/agent-loop implement GitHub issues #12 and #13 sequentially`. Review the plan before approving. Keep publication separate. Parallel execution, automatic cleanup and other hosts are outside this first release.

The [Controller candidate](skills/agent-loop/references/controller.md) requires Python 3.11+. Keep the verified bootstrap installed separately throughout migration. Use the candidate's public CLI with a fake ACP server and a disposable checkout. Install all sibling skills at the same candidate revision and use its absolute CLI path. The real OpenCode path stays unavailable for normal Controller Runs until the explicit controls and independent review have been verified.

Run the offline suite from the collection root with `python3 -B -m unittest discover -s tests`. It uses disposable Git repositories, simulated GitHub responses and a fake ACP server. The [OpenCode release check](docs/agents/agent-loop-evaluation.md) requires separate approval before model calls.
