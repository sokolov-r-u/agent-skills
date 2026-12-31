# Controller CLI

The Controller is the default for new OpenCode Runs. Require Python 3.11+, Git and the project's GitHub reader. The [Supervisor bootstrap](bootstrap.md) requires explicit user selection.

For a new local Run, omit all adapter fields. The Controller starts `opencode acp` with the existing environment. Do not construct a sandbox, reset HOME, supply a launcher or ask the developer to choose a host profile. Prepare the plan immediately; include the local execution permissions in the single launch proposal.

From the target checkout invoke `python3 -B <installed-agent-loop>/scripts/controller.py ACTION BRANCH` with a JSON object on stdin. The Integration Branch identifies the Run in this clone. Install the complete skill and its sibling skills outside the implementation checkout. Use a fresh branch name.

## Approve a plan

Call `plan` before the single launch question. Supply the repository, exact base, selected issue numbers, optional linked specification numbers, baseline evidence, proposed commands, explicit model and effort assignments and limits. Review the returned requirements, dependency order, branch, roles and limits. The `plan` and `approve` CLI actions share one user decision: present the complete implementation Run once and immediately submit its digest on acceptance.

This decision does not authorize model-based evaluations, including model-based pilots. Before any evaluation calls a model, separately approve its scope, exact model and effort assignments, and spending or usage limit.

The example below is for offline tests only. For real work omit `fixture_acp` entirely, use the approved role assignments and follow [Local OpenCode](#local-opencode).

```json
{
  "repo": "example/demo",
  "base": "<full HEAD SHA>",
  "issues": [12, 13],
  "specs": [10],
  "local_dependencies": true,
  "baseline": "Project tests passed at the base",
  "checks": [{"label": "whitespace", "argv": ["git", "diff", "--check"]}],
  "coordinator": {"model": "fixture/coordinator", "effort": "medium"},
  "roles": {
    "worker": {"model": "fixture/agent", "effort": "medium"},
    "advisor": {"model": "fixture/agent", "effort": "medium"},
    "standards": {"model": "fixture/agent", "effort": "medium"},
    "spec": {"model": "fixture/agent", "effort": "medium"},
    "integration": {"model": "fixture/agent", "effort": "medium"},
    "final_standards": {"model": "fixture/agent", "effort": "medium"},
    "final_spec": {"model": "fixture/agent", "effort": "medium"}
  },
  "limits": {"prompts": 30, "timeout_seconds": 120},
  "fixture_acp": "success"
}
```

Record the Coordinator's actual model and effort in the approval presented to the developer. The Controller does not dispatch the Coordinator. Set `local_dependencies` only when project policy allows it. Supply the actual test commands for the approved scope; the example covers whitespace only. Set per-ticket and final fix, attempt, consultation, question and failure limits when the defaults from the bootstrap would not suffice.

All roles use the session-local stdio MCP tool `submit_result`. The Controller publishes the schema for the assignment's operation and allowed outcomes and revokes its one-use token when the turn ends or is cancelled. A rejected submission returns safe field errors to the agent for correction in the same turn. Text messages do not drive Controller transitions.

The prompt cap includes one automatic missing-result retry per operation and assignment scope when recovery is safe. For review it retries only the unfinished axis; for work it requests the missing report on the unchanged staged tree. This does not consume an implementation correction round. The Controller verifies Git before advancing and can reconcile an authorized commit that exists even if its acknowledgement was lost. It stops before replaying ambiguous edits, when the tool is unavailable, or when the retry or prompt budget is exhausted. Provider quota failures do not use this retry.

Before approval, tell the developer that closing the tab or application may leave work running and consuming the approved budget. Show the Run ID, branch and terminal control commands. Closing an observer issues no request. The controller does not attach to tab lifetime.

## Local OpenCode

Run directly in the clean project checkout or a linked worktree at the approved base SHA. Approval switches that checkout to the new local Integration Branch. Leave all remotes intact. When remotes exist, at least one fetch URL must match the approved owner/repository path. Verify the source host and base before approval; a path match alone does not establish provenance. Disposable copies without remotes remain supported.

The Controller resolves `opencode` on PATH during planning and binds its absolute path and `acp` argument to the plan digest. Confirm `host_mode` is `opencode` and inspect `command` before approval. Set a positive `limits.prompts` cap. Planning does not start agents. The host must confirm the assigned model and effort before each session's first prompt.

Use the installed OpenCode with the current environment, provider access and permissions. The local `submit_result` tool only accepts the current assignment's result. It needs no external service or additional credentials. There is no additional process isolation. Review access to files, credentials, network and tools before approving. The Controller declines interactive ACP permission requests; tools already permitted by the host may execute without a request. Never push, create a PR or modify the tracker as part of a Run. Publication requires a separate user request.

For new Runs omit legacy `verification_acp`. Never reuse approval from a different execution environment. Keep existing Runs on their pinned installation.

## Run and control

A pending control request is not a stop acknowledgement. Check status and inspect the recorded child process group before accepting recovery when a stop is uncertain. The Controller owns transitions and the Integration Branch. Never run two Controllers against the same checkout.

| Action | Input |
| --- | --- |
| `approve` | `{"digest":"<approved digest>"}`. Creates the local Integration Branch and runs the plan until stopped or finished. |
| `pause` | `{}`. Requests a stop while running. Wait for status to confirm `paused`. |
| `resume` | `{}`. Explicitly resumes a paused or interrupted Run. When necessary, supply `preserve_work: true` after inspecting dirty edits, `confirm_stopped: true` after verifying old children stopped, and a `decision` for a pending question. |
| `cancel` | `{}`. Requests a stop while running or cancels an already confirmed paused Run. Preserves edits, branch and local history. |

If an interrupted work turn has no accepted result, reconcile any unfinished Git operation and stage the intended changes before resuming; the Controller requests the missing report, not a repeat implementation. After a failed check, stage the corrected tree and pass `preserve_work: true`. If a commit attempt is unverified and `HEAD` is unchanged, including when the agent reports a blocker, inspect any hook or other side effects before passing `confirm_commit_not_applied: true`. An existing valid commit never needs this confirmation.

If OpenCode relays `subscription_sharing_usage_limit_exceeded` through ACP, the Controller records the model provider's quota failure and stops without retrying. Restore the provider's subscription capacity before explicitly resuming. For other host errors, use the failed ACP method, any recorded JSON-RPC code and the stop timestamp to correlate with the local OpenCode log. Checkpoints do not store raw host error payloads.

On an unexpected stop, `approve` and `resume` return the saved outcome or a structured error when possible. A process killed before it can reply may return neither. The Run Coordinator reports the interruption in the originating chat after checking the latest available checkpoint; a missing reply does not authorize another launch.

## Inspect from a terminal

From the clone or any linked worktree, use the installed Controller script. Substitute its actual path in these examples:

```sh
python3 -B <installed-agent-loop>/scripts/controller.py list
python3 -B <installed-agent-loop>/scripts/controller.py status --run feature/demo
python3 -B <installed-agent-loop>/scripts/controller.py watch --run feature/demo
python3 -B <installed-agent-loop>/scripts/controller.py logs --run feature/demo --limit 40
python3 -B <installed-agent-loop>/scripts/controller.py metrics --run feature/demo --json
```

`--help` lists the commands. `--run` accepts an Integration Branch or the Run ID from `list`; omit it if the clone has only one Run. If a branch and an ID match different Runs, use `--run branch:BRANCH` or `--run id:ID`. Each command accepts `--json`. `watch --json` emits one JSON object per changed view; Ctrl+C ends only the watch. `logs` shows the most recent 20 events by default. The older `status BRANCH` invocation still emits JSON; it no longer needs `{}` on stdin.

These commands read saved checkpoints and never start or contact the execution host, call a model, write state or take ownership. `status` shows the saved phase, active work, verified and blocked tickets, last recorded progress and usage. A recent heartbeat is evidence of a recent checkpoint. A stale or unknown heartbeat leaves activity and stop acknowledgement uncertain. Even when the last saved phase is `executing`, status does not establish that the Controller or children are currently running. `recorded_child_groups` contains the last saved process group IDs for stop verification; the IDs do not establish current activity or identity. A separate control file, if present, only shows a pending request for the checkpoint's execution epoch.

Terminal views use event and ticket metadata. They omit frozen tracker text, free-form evidence and reasons, commands, session identifiers and tool payloads. Treat the underlying checkpoint as private. When the ticket records do not cover the planned order, `status` flags incomplete ticket data and shows only recorded outcomes. Usage values reflect saved reports; unavailable measurements are `unknown` in text and `null` in JSON. If sequence numbers are missing or out of order, or the dispatch count disagrees with the saved prompt count, `logs` still shows available records and totals derived from the event history are unknown. A token or cost total also requires a cumulative report for that measurement from each dispatched session's latest prompt. Prompts count Controller dispatches and do not measure provider model calls. Cost shows only host-reported amounts, grouped by currency. `metrics` shows requested and confirmed model and effort, plus reported context usage and capacity, for the latest recorded dispatch per role. `logs` shows these fields and their sources on the corresponding dispatch, session and context events.

When an individual event record is malformed, `logs` skips it and `status` still shows the last readable event. History-derived totals remain unknown.

Use the [public CLI acceptance tests](../../../tests/test_controller.py) from a development checkout to reproduce the disposable fixture. The matched [#51](https://github.com/sokolov-r-u/agent-skills/issues/51) exercise used isolated OpenCode and a synthetic tracker. Get separate approval for the scope, exact model assignments and budget of every model-based evaluation. Never substitute an approved model silently. Publication also requires separate approval.
