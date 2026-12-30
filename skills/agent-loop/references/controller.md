# Controller CLI

The Controller is the default for new OpenCode Runs. Require Python 3.11+, Git and the project's GitHub reader. The [Supervisor bootstrap](bootstrap.md) requires explicit user selection.

For a new local Run, omit all adapter fields. The Controller starts `opencode acp` with the existing environment. Do not construct a sandbox, reset HOME, supply a launcher or ask the developer to choose a host profile. Prepare the plan immediately; include the local execution permissions in the single launch proposal.

From the target checkout invoke `python3 -B <installed-agent-loop>/scripts/controller.py ACTION BRANCH` with a JSON object on stdin. The Integration Branch identifies the Run in this clone. Install the complete skill and its sibling skills outside the implementation checkout. Use a fresh branch name.

## Approve a plan

Call `plan` before the single launch question. Supply the repository, exact base, selected issue numbers, optional linked specification numbers, baseline evidence, proposed commands, explicit model and effort assignments and limits. Review the returned requirements, dependency order, branch, roles and limits. The `plan` and `approve` CLI actions share one user decision: present the complete proposal once and immediately submit its digest on acceptance. Include any pilot scope in that proposal.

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

Before approval, tell the developer that closing the tab or application may leave work running and consuming the approved budget. Show the Run ID, branch and terminal control commands. Closing an observer issues no request. The controller does not attach to tab lifetime.

## Local OpenCode

Run directly in the clean project checkout or a linked worktree at the approved base SHA. Approval switches that checkout to the new local Integration Branch. Leave all remotes intact. When remotes exist, at least one fetch URL must match the approved owner/repository path. Verify the source host and base before approval; a path match alone does not establish provenance. Disposable copies without remotes remain supported.

The Controller resolves `opencode` on PATH during planning and binds its absolute path and `acp` argument to the plan digest. Confirm `host_mode` is `opencode` and inspect `command` before approval. Set a positive `limits.prompts` cap. Planning does not start agents. The host must confirm the assigned model and effort before each session's first prompt.

Use the installed OpenCode with the current environment, provider access and permissions. There is no additional process isolation. Review access to files, credentials, network and tools before approving. The Controller declines interactive ACP permission requests; tools already permitted by the host may execute without a request. Never push, create a PR or modify the tracker as part of a Run. Publication requires a separate user request.

For new Runs omit legacy `verification_acp`. Never reuse approval from a different execution environment. Keep existing Runs on their pinned installation.

## Run and control

| Action | Input |
| --- | --- |
| `approve` | `{"digest":"<approved digest>"}`. Creates the local Integration Branch and runs the plan until stopped or finished. |
| `status` | `{}`. Reads the latest checkpoint without calling a model or acquiring the Controller's writer lock. |
| `pause` | `{}`. Requests a stop while running. Wait for status to confirm `paused`. |
| `resume` | `{}`. Explicitly resumes a paused or interrupted Run. When necessary, supply `preserve_work: true` after inspecting dirty edits, `confirm_stopped: true` after verifying old children stopped, and a `decision` for a pending question. |
| `cancel` | `{}`. Requests a stop while running or cancels an already confirmed paused Run. Preserves edits, branch and local history. |

A pending control request is not a stop acknowledgement. An uncertain stop remains interrupted. Check status and inspect the recorded child process group before accepting recovery. The Controller owns transitions and the Integration Branch. Never run two Controllers against the same checkout.

## Local evidence

Status includes ticket outcomes, critical transitions, checks, Git identities, model and effort confirmed by session configuration, elapsed time, ACP sessions, resumed prompts, tool records and context observations. Unknown provider usage, billing and human time are represented as null. Invocation counts do not estimate model calls. The event history lives with the checkpoint under the Git common directory. Keep it private; checkpoint state contains frozen tracker requirements. The event history omits prompts, tool payloads and private reasoning.

Use the [public CLI acceptance tests](../../../tests/test_controller.py) from a development checkout to reproduce the disposable fixture. The matched [#51](https://github.com/sokolov-r-u/agent-skills/issues/51) exercise used isolated OpenCode and a synthetic tracker. A Run approval does not cover additional model-based experiments or publication.
