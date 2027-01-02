# Native Pi Agent Loop

## Sequential Controller migration (#72)

`native.ts` exposes `createNativeAgentLoop` for the Pi window owner. The caller supplies the installed SDK runtime, an installation fingerprint, and a read-only tracker adapter. The tracker supplies resolved ticket and linked-spec IDs, blockers, and complete issue snapshots; `plan.ts` freezes those inputs and the latest Agent Brief. The Controller does not register a slash command or a model-callable launch tool. Wiring the interactive entry, tracker resolution UI, and revised-plan approval is [#73](https://github.com/sokolov-r-u/agent-skills/issues/73).

A Run needs an exact plan digest to start or resume. It uses a dedicated linked worktree, in-memory SDK role sessions and native v1 checkpoints in a private SQLite database in the Git common directory. A live owner prevents another Controller from dispatching. Only the Controller can advance the Integration Branch: it checks the index against the reviewed tree, journals the exact commit object, and advances the ref with a compare-and-swap. Recovery verifies that exact object, not just its subject. Neither Python checkpoints nor Python runtime code are used. Pause/stop revoke assignment tools immediately and request SDK cancellation. A stalled prompt cannot retain the lease or submit late changes through fenced tools. Verification processes are stopped separately. If the OS does not confirm that a verification process group exited, its checkpoint blocks further Runs in the repository until the group disappears. A developer can explicitly adopt a staged interrupted candidate by supplying its exact tree to `resume`; this only permits report-only recovery and does not carry review approval to the new tree.

The SDK roles can read tracked Git snapshots; only an active Worker can stage regular text edits, request review or consult the Advisor. Report-only Workers and reviewers cannot mutate the candidate. Approved verification commands run as explicit argv, not model-generated shell commands. These controls are not an OS sandbox for approved commands, the installed Pi runtime or other local processes. SDK dispatch counts and elapsed-time limits are enforced separately from provider usage, which is currently unmeasured. Use disposable offline inputs; live evaluation requires separate approval. This is not a release or installation gate.

### Worker consultations (#52)

- `ask_advisor` takes the assignment binding and a batch of unresolved questions, evidence, alternatives, a recommendation and consequences. The Controller sends technical batches to one logical Advisor on demand and returns its structured reply directly to that Worker. The Advisor can read the bound tree and submit a result, but cannot edit, consult or dispatch. Reviewers receive neither consultation tools nor the advisory discussion.
- The Controller permits at most two batches per ticket (including its corrections) or final integration correction scope; an approved plan can set a lower limit. One clarification per batch is allowed on the same staged tree. Replacement Advisor prompts still count against the approved Run prompt and time limits. A lost session can be retried once on the same approved model and effort; unavailable, stale or unknown context does not trigger a provider fallback. A replacement gets relevant checkpointed questions, advice and choices instead of relying on the old transcript.
- Use `record_decision` to log consequential choices, their evidence, rejected alternatives, outcomes and affected tickets. A Worker can disagree with evidence but must resolve a consultation or submit a `dispute` bound to it before review. An unrelated developer decision leaves the consultation open. Report-only recovery can resume a pending question on its bound tree and record the choice without opening a new batch or editing. Unresolved disputes pause the Run. Changes to scope, architecture, access or budget bypass the Advisor when identified by the Worker; the Advisor can also flag them. They require a revised approved plan, not an ordinary resume decision. Revised-plan entry is tracked in #73.
- `inspect` exposes `consultationLog` and `workerChoices` from the durable checkpoint. These are decision evidence, not proof of verification or authority to change other tickets. The automated tests exercise these boundaries with a simulated host and Pi's offline faux provider; no live evaluation was run.

Run the Controller tests with Node 22.19+ and Git on a Unix host:

```sh
node --test extensions/agent-loop/controller.test.ts
```

To additionally typecheck and exercise real Pi 1.12.0 SDK sessions with the offline faux provider, use the development-only dependencies:

```sh
cd extensions/agent-loop
npm install --ignore-scripts --no-package-lock
npm run typecheck
npm test
```

See the [regression inventory](../../docs/agents/agent-loop-test-inventory.md) for what the tests replace and what remains pending. The Python Controller, its test suite and the independent feasibility fixture below remain comparison material.

## Feasibility fixture (#71)

[#71](https://github.com/sokolov-r-u/agent-skills/issues/71) — **Go for an incremental offline port on Pi 1.12.0, under the clarified invocation requirement. Not a release decision.** The developer invokes `/agent-loop` to prepare a plan; the agent does not choose Agent Loop as part of ordinary work. The native fixture has no launch tool or automatic dispatch and starts Workers only after plan approval. It does not claim to authenticate the origin of a registered slash command. Accidental invocation in a real agent installation is deferred to later use.

Do not install these disposable probe extensions into project or user configuration. They only operate with the synthetic runner's environment and paths.

## Reproduce offline

From the collection root, with Pi 1.12.0 and Git on `PATH` and Python 3.11+ on a Unix host with a PTY:

```sh
python3 -B -m unittest discover -s extensions/agent-loop/fixture -v
```

Verified on macOS arm64 with Node 26.15.1 and Python 3.15.3. The runner uses a temporary home, credentials-free environment, `PI_OFFLINE=1`, no saved host session, no discovered resources, and no active host tools or MCP. It submits input through the real TUI editor using a PTY; it does not claim to establish physical keystrokes. Trace files, the synthetic Git repository, and the linked worktree are disposable. No provider requests, live model evaluation, tracker changes, or publication are part of the fixture. `PI_OFFLINE` disables startup networking, not network access at OS level.

## What the native run exercises

The fixture uses the real Pi CLI and `createAgentSession`, real extension hooks, the Pi tool dispatcher, and real Git. Pi's `fauxProvider` supplies deterministic, offline model responses; agent sessions are not fakes. This proves integration behavior, not model judgement, review quality, or provider cancellation.

| Scenario | Checked outcome |
| --- | --- |
| Cancel the displayed fixed plan | No Worker dispatch, no linked worktree. |
| Approve and run A1 → B → A2 | Three commits on the linked worktree branch; original HEAD and checkout remain unchanged. A2 sees A1 in the same eligible Worker transcript; B uses a separate session. The fixture checks known synthetic context usage against the 45% threshold before reusing A for A2. |
| `ask_advisor` / `request_review` | Real tool round trips: one shared Advisor; fresh Standards and Spec sessions for each task. The Advisor reads only the fixture seed and each reviewer reads only the current candidate. Exact model-visible allowlists exclude delegation tools for those roles and shell or generic file tools for all roles. The Worker can write only the assigned fixture file via a scoped tool. |
| Progress, read-only question, pause and explicit resume | TUI renders B as running. A fixed read-only question answers from Run state while the SDK prompt is pending, without starting another turn or dispatch. Pause request and acknowledgement are separate; B resumes only on an explicit command. |
| Exit during an active Worker | Closing Pi cancels the held B prompt without committing B. On restart, explicit recovery blocks on unexpected worktree edits and leaves them intact. |
| Exit after A1 commit but before checkpoint update | No startup dispatch. Explicit resume reconciles the commit against its parent, subject, changed path and content; new sessions replace in-memory sessions lost at exit. Only B and A2 commit after recovery, with A1 present once. |

Role-session creation traces carry the same PID as the host in the A/B/A run. Git is the only explicit subprocess in the run extension; the code uses no ACP or recursive delegation. The test does not monitor the OS process tree. Context is sampled using the SDK; one run reported 0 tokens for fresh sessions and 247/253/317 after A1/B/A2. These are synthetic context estimates, not measured provider usage. Missing samples would remain `null`. The status question is deterministic, not a Coordinator model answer.

The fixture is intentionally not a production Controller. It does not implement tracker resolution, plan revisions, cross-process ownership, arbitrary checkpoint/dirty-tree recovery, a permission sandbox, or live limits and accounting. The synthetic reviewer axes use identical read capabilities and scripted checks, not independent model judgement. Exit during an active prompt was tested before its first tool call, not during a nested consultation or review. The recovery exercise covers one controlled commit window and fail-closed dirty worktree detection, not every crash or filesystem failure. Later work must validate these boundaries before release.

## Earlier command delivery observation

The separate observation-only probe is retained as evidence, not as the gate for this fixture. On Pi 1.12.0 the editor, a TUI startup argument, and another extension calling `sendUserMessage` with `expandPromptTemplates: true` all reach the registered command handler with the same arguments, `mode: "tui"`, `hasUI: true`, and idle status. The `input` hook is skipped. Ordinary editor prose and extension messages with default expansion reach `input` with different sources; `--print` reaches the command in mode `print`. See the [original source inspection](https://github.com/sokolov-r-u/agent-skills/issues/71#issuecomment-8246699824). A TUI check is not proof of human origin, and plan approval is a separate dispatch gate, not evidence about command origin.
