# Store resumable execution state in the Git common directory

Linked worktrees need to share a Run even when the original conversation is unavailable. A file in a checkout can be staged accidentally and may be absent from another worktree. Agent Loop will store each Run under `agent-loop/sessions/<run-id>/` relative to the directory resolved by `git rev-parse --git-common-dir`.

## Consequences

Use versioned, atomically written checkpoints and a per-run lock. On resume, reconcile recorded progress with the actual branches, commits and working files before continuing.

This requires local write access and ties recovery to the clone. Preserve state through human review and failed or partial publication. Automatic cleanup requires verified publication of the completed Run, preservation of durable decisions and confirmation that no needed local work will be lost.
