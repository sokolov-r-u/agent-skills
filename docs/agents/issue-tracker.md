# GitHub Issues

Use GitHub Issues in `sokolov-r-u/agent-skills` for issue tracking and spec and ticket publication. Pass `--repo sokolov-r-u/agent-skills` to `gh` issue commands to target the intended repository.

Use `gh issue list` and `gh issue view` to find and read issues. Use `gh issue create` to publish an issue, `gh issue edit` to update it, and `gh issue comment` to record findings or decisions. When closing an issue, post the reason before running `gh issue close`.

Use GitHub sub-issues to link child tickets and native issue dependencies to record blockers. Where native relations are unavailable, record `Part of #<parent>` or `Blocked by: #<issue>` in the child issue body. A ticket is unblocked when all its blockers are closed.

Apply labels according to [triage labels](triage-labels.md).

**Agent Loop exception:** Within one explicitly approved Run only, a selected blocker can satisfy a dependency after required checks and independent review pass and the result is available on the Integration Branch. Independently verified existing behavior also qualifies. Recheck availability after recovery. Keep tracker status and edges intact. External blockers, other Runs and standalone workflows retain the closed-blocker rule. See [ADR 0001](../adr/0001-separate-tracker-and-execution-state.md).

**PRs as a request surface: no.**
