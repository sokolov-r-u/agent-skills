# Run Agent Loop as a native Pi extension

The Python Controller launches external OpenCode processes and owns their transport, permissions, result delivery and shutdown. Operational experience made control and recovery across these boundaries the main concern. We chose a TypeScript Pi extension for the next implementation. The [#71 offline fixture](../../extensions/agent-loop/README.md) supports an incremental port; production execution and release remain unverified.

The extension owns one Run in the developer's window. It manages role sessions directly through the Pi SDK and exposes scoped tools. Closing Pi stops execution. Recovery requires an explicit command. A separate application, reusable host layer and background service would introduce lifecycles we do not need.

## Consequences

- Keep [Controller authority](0006-controller-owned-execution.md), [dependency rules](0001-separate-tracker-and-execution-state.md) and [clone-local checkpoints](0004-store-run-state-in-git-common-directory.md). For Pi this supersedes the replaceable adapter, ACP and MCP delivery choices in ADR 0006 and the skill-specific role instructions in [ADR 0005](0005-supervised-execution.md).
- Keep assignment validation, independent review and commit authorization inside the extension. Shared skills remain usable independently. A dedicated linked worktree isolates each Run.
- Develop and test under `extensions/agent-loop/` here. Move the verified extension to `dotfiles` ([#75](https://github.com/sokolov-r-u/agent-skills/issues/75)) only after the [release gate (#74)](https://github.com/sokolov-r-u/agent-skills/issues/74). Python Runs finish on their original installation. Pi never imports their state.
- If native sessions cannot enforce the required boundaries, stop for a new decision. No silent fallback to external processes.
