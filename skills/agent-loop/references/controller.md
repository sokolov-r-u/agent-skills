# Controller CLI

The Controller is the default for new OpenCode Runs. Require Python 3.11+, Git and the project's GitHub reader. The matched [#51](https://github.com/sokolov-r-u/agent-skills/issues/51) exercise used isolated OpenCode and a synthetic tracker. Treat real GitHub execution as a separately approved pilot. If prerequisites fail, stop. The [Supervisor bootstrap](bootstrap.md) requires explicit user selection.

From the target checkout invoke `python3 -B <installed-agent-loop>/scripts/controller.py ACTION BRANCH` with a JSON object on stdin. The Integration Branch identifies the Run in this clone. Install the complete skill and its sibling skills outside the implementation checkout. Use a fresh branch name.

## Approve a plan

Call `plan` with the repository, exact base, selected issue numbers, optional linked specification numbers, baseline evidence, approved commands, explicit model and effort assignments, limits and one adapter. Review the returned requirements, dependency order, branch, roles and limits before approving the exact digest.

The example below is for offline tests only. For real work use the [isolated host profile](#isolated-host-profile) and the approved role assignments.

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

## Isolated host profile

Run directly in the clean project checkout or a linked worktree at the approved base SHA. Approval switches that checkout to the new local Integration Branch. Leave all remotes intact. When remotes exist, at least one fetch URL must match the approved owner/repository path. Verify the source host and base before approval; a path match alone does not establish provenance. Disposable copies without remotes remain supported.

Give the Controller read access to the named repository and issues. Keep tracker credentials and Git publishing credentials outside the agent sandbox. Restrict its commands to approved local operations. Never push, create a PR or modify the tracker as part of a Run. Publication requires a separate user request.

Run OpenCode in the approved sandbox. OpenCode's permission configuration alone does not provide process isolation. Replace `fixture_acp` with `verification_acp`, an object with the approved sandboxed ACP launch `argv`, a `sandbox` description and the separate `approval` reference. Set an explicit `limits.prompts` cap. The ACP command inside the sandbox is `opencode acp`. Plan approval binds the configuration to the adapter command, models, effort and cap. Confirm `host_mode` is `verification` before approval. The host must advertise and confirm model and effort before prompting. Verify pause, cancellation, recovery and independent reviews under this same host and permissions profile before claiming normal Run support.

When a host profile uses a shell wrapper, expose the exact approved invocations for inspecting the parent and staged tree, inspecting the branch against its base, staging scoped changes, and creating the authorized commit. Validate those invocations in the sandbox before dispatch. Role prompts must be able to use the wrapper without guessing its command syntax.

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

Use the [public CLI acceptance tests](../../../tests/test_controller.py) from a development checkout to reproduce the disposable fixture. Real host support and matched evaluation [#51](https://github.com/sokolov-r-u/agent-skills/issues/51) require separate approval of scope, models and budget.
