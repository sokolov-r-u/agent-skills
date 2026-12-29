# Supervisor CLI

From the project checkout, invoke `python3 -B <installed-agent-loop>/scripts/loop.py ACTION BRANCH` with one JSON object on stdin (`{}` for no arguments). Use a quoted heredoc or safe JSON serialization. Never interpolate tracker content into commands. Branch identifies one Run in this clone. Use a fresh name per Run. Requires a POSIX host, Python 3.10+, Git, authenticated `gh` with `parent` and `blockedBy` issue fields, and the actual `OPENCODE_SESSION_ID` environment variable.

Check exit status and `ok`. On failure read `error` and inspect `status` before retrying. No helper calls models. Host permissions, user approval, code quality, project policy and reported evidence remain Supervisor responsibilities.

## Plan

`doctor` takes `repo` (owner/name), `delegation` (boolean host attestation), `models` (observed selectable IDs including variants). `plan` takes the same fields plus the following. Example after confirming these models and the local dependency policy:

```json
{
  "repo": "example/demo",
  "delegation": true,
  "models": ["openai/gpt-6.3-astra#medium"],
  "roles": {
    "supervisor": "openai/gpt-6.3-astra#medium",
    "worker": "openai/gpt-6.3-astra#medium",
    "advisor": "openai/gpt-6.3-astra#medium",
    "reviewer": "openai/gpt-6.3-astra#medium",
    "final_reviewer": "openai/gpt-6.3-astra#medium"
  },
  "base": "<full HEAD SHA>",
  "baseline": "Project suite: 24 passed",
  "issues": [12, 13],
  "specs": [10],
  "ready_label": "ready-for-agent",
  "local_dependencies": true,
  "limits": {"attempts":2,"questions":2,"consultations":2,"clarifications":1,"task_fixes":1,"final_fixes":2,"failures":3}
}
```

`plan` fetches GitHub issues and parents, including comments. `specs` adds other linked specs. Review the snapshots and returned digest before approval. `local_dependencies` defaults to false. `limits` defaults to the values above. One task at a time; ordinary retries, review corrections and consultation rounds count separately. `failures` conservatively pauses at consecutive blocked tasks; stop earlier for a shared outage.

`approve` takes the exact `digest` after consent and creates the branch. `snapshot` takes numeric `issue` to retrieve frozen source material. `status` returns the plan, tasks, decisions, active work and dependency-ready candidates. During execution, mutations return compact progress and the active assignment. The next decision ID uses the returned `decision_count`. Disregard candidates when paused or active.

## Execution actions

| Action | Input and effect |
| --- | --- |
| `start` | Numeric `issue` from `ready`; rechecks sources and records the start revision. |
| `ask`, `consult`, `clarify` | `question` summarizing one batch, consultation or consultation follow-up. Count before dispatch. |
| `decision` | `scope` (`task`, `run`, `project`), `choice`, `reason`; include relevant question, alternatives, evidence and consequences. No secrets. |
| `retry` | `reason` for a new implementation attempt. |
| `submit` | `passed: true` and a nonempty `checks` summary after verification. Add `satisfied: true` only for unchanged task claims. Returns `active.tree`. On final verification failure submit `passed: false` with evidence to consume a correction round. |
| `review` | `tree` from submission, `standards`, `spec`, `tests` as nonempty evidence summaries and `required` as an array of unresolved findings. Empty means passed. `working` means fix, `exhausted` means block. |
| `integrate` | After the authorized Worker commit. Verifies clean tree, parent, ticket reference and approved tree. Use `#12` or `owner/repo#12` for the approved repository. |
| `block` | Supply `reason` for the active assignment. With no active assignment, also supply numeric `issue` to block the first ready ticket that cannot start. Its dependents stay pending. Preserve unfinished edits and pause if the checkout is unsafe. |
| `final` | After all eligible work, start whole-branch verification; use the same submit and review actions. |
| `resume` | Check ownership and Git first. For another session require explicit confirmation that the old Supervisor stopped before passing `takeover: true`. For confirmed unfinished work, `preserve_work: true` retains edits. After resolving systemic failures pass `resolved: true`. If an authorized commit already exists, resume validates and integrates it. Read the resulting state before issuing another command. |

Checkpoints live below the Git common directory in `agent-loop/sessions` keyed by a digest of the branch. Keep them private: snapshots can contain nonpublic requirements. No automatic migration or cleanup in this release.
