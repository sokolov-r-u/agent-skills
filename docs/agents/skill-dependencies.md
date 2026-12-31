# Skill dependencies for Agent Loop

Use this guide when changing a shared skill or updating it from upstream. Supervised execution is available in the separately installed bootstrap. The Controller candidate exercises its role handoffs with a fake ACP server. Standalone skills retain their own entry points.

## What to check when a skill changes

| Changed skill | Existing behavior to preserve | Planned Agent Loop compatibility check |
| --- | --- | --- |
| [grill-me](../../skills/grill-me/SKILL.md) | [grilling](../../skills/grilling/SKILL.md) resolves questions in rounds; [domain-modeling](../../skills/domain-modeling/SKILL.md) records agreed terms and decisions. An independent reviewer checks the proposal early and after material changes; final confirmation uses the latest applicable review. | Design produces agreed requirements for documentation. Discussion alone cannot authorize execution. |
| [to-spec](../../skills/to-spec/SKILL.md) and [to-tickets](../../skills/to-tickets/SKILL.md) | Publish agreed work to the configured tracker and preserve ticket dependencies. | Accept a self-contained spec or resolve individual tickets and their blockers. A direct reference skips planning discussions, but still requires plan approval. |
| [triage](../../skills/triage/SKILL.md) | Respect the project's state labels and the latest Agent Brief. | Verify that the Worker and Spec reviewer receive the same approved requirements, including exclusions. |
| [implement](../../skills/implement/SKILL.md) and [tdd](../../skills/tdd/SKILL.md) | Keep agreed testing boundaries, verification and review before delivery. Standalone work generally ends in the working tree. | The Worker follows the shared requirements, hands review to the Supervisor and commits only after authorization. See [ADR 0005](../adr/0005-supervised-execution.md). |
| [code-review](../../skills/code-review/SKILL.md) | Keep Standards and Spec independent, preserve the fixed point and check fixes for regressions. | The Supervisor dispatches both reviewers directly. Check that Spec assesses test adequacy at task and branch level, including interactions across tasks. |
| [pr](../../skills/pr/SKILL.md) | Publish only on request, verify the destination and preserve unrelated work. | On explicit invocation, match the Run to the branch, reference completed issues and retain recovery data if publication fails. Ordinary PRs require no Run. |

## Configuration boundary

[setup-matt-pocock-skills](../../skills/setup-matt-pocock-skills/SKILL.md) can generate project configuration. Agent Loop consumes the project's tracker, label and domain rules regardless of how they were written. Check both new and existing configurations when templates change. Offer a targeted update for incompatible rules and preserve local edits.

For example, if B depends on open ticket A, confirm that ordinary tracker queries still report A as a blocker. With the [run-local exception](../adr/0001-separate-tracker-and-execution-state.md) enabled, B may start only after A's result is verified and available in that Run. Repeat with a different Run to check that the exception does not leak.

## Review evidence

Exercise the standalone path and each affected handoff. Record the input, expected behavior, observed result and any unverified paths. For example, give `implement` a ticket with a required review fix: standalone delivery should leave reviewed edits in the working tree; supervised delivery should return the finding to the Worker and require follow-up review before commit authorization.
