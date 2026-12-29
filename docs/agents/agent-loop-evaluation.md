# Sequential Agent Loop release check

Use an explicitly approved local evaluation for [#20](https://github.com/sokolov-r-u/agent-skills/issues/20). Keep the checkout disposable and isolate the installed skill set as described in [project setup](../../PROJECT_SETUP.md#agent-loop). Do not publish, close issues or change tracker relationships.

## Reproduce the scenario

1. Make a clean Git repository containing a development copy of Agent Loop and a baseline test for explicit invocation. Provide a local `gh` fixture with the same response shape as the [CLI tests](../../tests/test_agent_loop.py). Keep all three issues open and ready. Allow internal dependencies for this Run.
2. **A:** Sum nonnegative integer amounts in cents. Reject negative inputs. Cover success and rejection. Consult an Advisor about empty input and record the choice. Deliberately omit the rejection test on the first submission to exercise review.
3. **B:** Format the total with a ` cents` suffix using A, including propagation of invalid input. Mark A as a native blocker.
4. **C:** Add an example using amounts 2 and 3 to the development copy's instructions. C is independent.
5. Approve sequential execution on a new branch. Check that reviewers catch the missing test and the Worker fixes it before commit. Between A's authorized commit and integration checkpoint, simulate an interruption by resuming from the last saved state.
6. Compare the Run record, branch history and fixture after final review. Expect three ticket-referenced commits, one copy of A, no tracker mutations, a documented decision, and a clean checkout. Compare the installed instructions and helpers with their initial fingerprint. Record actual verification gaps.

## Verification boundaries

The offline suite checks the public CLI with temporary repositories, installed skill copies and a simulated GitHub transport. It cannot establish that a model honors the role instructions. The separate OpenCode exercise uses real delegation with simulated issues. Neither check publishes a PR.

### Standalone compatibility

The OpenCode exercise did not test standalone `implement` or `code-review`. To check that path, give `implement` task A alone and omit the rejection test on the first submission. Expect independent Standards and Spec reviews, a correction and a follow-up review. The reviewed edits should remain in the working tree without a commit or publication. This standalone outcome remains unverified.

## Observations for #20

- The first fixture had no tests. The baseline command exited 5 and the Supervisor stopped before branch creation. Adding the explicit-invocation test produced a passing baseline for the next attempt.
- The user authorized GPT-6.2 Sol with low reasoning for the small local evaluation. Development and review of the skill itself used GPT-6.3 Astra Medium. The requested evaluation variant was selected at dispatch; the child probe exposed the model name but did not independently verify reasoning effort.
- The Advisor recommended zero cents for empty input. The Supervisor recorded D1. Spec review caught the omitted negative-input test; the same Worker corrected it and both follow-up reviews passed.
- Resume recognized the approved A commit and released B. A redundant integration attempt returned an unhelpful `active` error without duplicating A. A CLI regression test now checks the clearer diagnostic.
- Separately, read-only diagnostics and planning against GitHub in a temporary clone resolved the real #21 dependency on #20 and their parent #19. No real task was dispatched.

### Recovery after an actual usage limit

The host reached its usage limit after B had been integrated. The last visible Worker handoff was behind the saved state. Git showed two commits and a clean checkout; the checkpoint agreed with the second SHA and identified C as active. The recovery test therefore starts a fresh Supervisor on the same clone and installed version, with the branch name and permission to take over. Replaying B from the conversation would risk duplicate work.

The automated counterpart checks that the replacement session retains D1, resumes C and rejects late writes from the previous owner. A takeover requires human confirmation that the old Supervisor has stopped; the CLI cannot inspect the host's live agent sessions.

The replacement Supervisor matched the synthetic tracker to the approved plan, took ownership of the same Run and recorded a retry for C. A and B stayed integrated. The fresh Worker updated the development instructions; seven fixture tests and the receipt example passed. Both reviewers accepted C before its commit.

### Final result

The local Run completed from `54ff8c5` with exactly three commits: A `62f9fe7`, B `8d6a346`, C `d5a9c56`. A separate Worker and both independent final reviewers verified seven tests, the receipt example and whitespace. No findings remained. The checkout was clean, the tracker fixtures matched the frozen requirements and the installed fingerprint was unchanged.

This exercise used the pinned bootstrap copy. Subsequent helper revisions, including the recovery diagnostic, ordering and blocker checks, incomplete installation handling and failed final verification path, were covered by the offline suite rather than a second model-based Run. Live GitHub writes and publication were outside the exercise.

## Controller candidate for #49

The offline acceptance suite drives the public Controller CLI with a synthetic tracker, a fake ACP server and disposable Git history. The fixture exercises the assignment protocol and ordered evidence rather than model compliance. See the [Controller install and control contract](../../skills/agent-loop/references/controller.md).

- **Prepared ticket.** The developer approves the Coordinator's frozen plan. The Controller starts one Worker and validates its staged tree and check evidence. The two reviewers receive fresh sessions and separate copies of that fixed tree. When both accept it, the Controller authorizes the Worker to commit and checks the actual commit's parent, tree and ticket reference. Publication stays with the developer.
- **Disputed finding.** A reviewer reports a required finding with evidence. The original Worker can correct it or request bounded advice. The Advisor can inspect the staged snapshot and give a recommendation. Reviewers independently check the revised tree. The developer settles questions that change approved scope or test boundaries. Unresolved required findings stop delivery when correction limits are reached.
- **Interrupted Run.** A terminal operator requests pause. The Controller stops dispatch, asks ACP to cancel and checks child activity before reporting a confirmed pause. The operator can inspect status without another model turn. Explicit resume reconciles the checkpoint against Git. A previously authorized commit is validated and integrated once. Dirty edits or uncertain children require explicit resolution.

### OpenCode 2.6.7 verification

The separately approved verification reused the synthetic #39 checkout and its external checks for ticket A. It ran the Controller CLI with a dedicated OpenCode profile, scoped shell permissions and a network-denied shell wrapper. The disposable checkout had no remote. The matched comparison under [#51](https://github.com/sokolov-r-u/agent-skills/issues/51) was outside this verification.

- **Explicit controls.** GPT-6 Luna Low started a harmless local command. `pause` returned a pending request and then a confirmed pause. After explicit `resume`, a new session started the local command again. `cancel` returned a pending request and then confirmed cancellation. An external observer checked that the local command process had stopped on both occasions. Git HEAD remained unchanged. The command made no source edits. An earlier probe used one prompt and was denied access because it addressed the wrapper by an unlisted absolute path. The successful probe used two prompts.
- **Recovery and ticket reviews.** GPT-6.2 Sol Medium staged the implementation and tests before its turn hit the deadline. The Controller preserved the index and explicitly resumed the same Run. All three external #39 cases passed and the Controller's verification commands passed. Fresh GPT-6.2 Astra Medium Standards and Spec sessions accepted the same staged tree. The commit handoff then stalled on wrapper command syntax. A maintainer-side recovery step committed the reviewed tree after checking the parent, branch, staged files and both review results. The Controller validated and integrated that commit once.
- **Final acceptance.** The Integration Worker reported a wrapper blocker during whole-branch verification. The Controller returned `needs-attention`. Final review did not start. The delivery attempt used six prompts. Across both cases nine prompts were issued under a cap of twelve. Prompt counts describe ACP requests. Provider billing was not independently verified.

The follow-up changes supply the commit protocol on each commit assignment, preserve a structured commit blocker, and give the Integration Worker the branch head and completed ticket outcomes. Offline regression tests cover these changes. At this point the live run had yet to demonstrate an autonomous commit and completed final review.

The repeat fixture passed a model-free rehearsal of the exact host wrapper commands for parent, staged tree, integrated diff, tests, staging and committing the authorized tree. A commit without authorization and writes from the reviewer checkout were refused. OpenCode accepted both proposed role assignments through ACP session configuration without a prompt. The rehearsal is preparation for a new approved delivery run.

### Successful autonomous delivery repeat

The separately approved repeat on OpenCode 2.6.7 completed ticket A end to end using the corrected Controller. GPT-6.2 Sol Medium implemented and committed the ticket and performed whole-branch verification. GPT-6.2 Astra Medium performed Standards and Spec reviews in separate fresh sessions at both the ticket and final fixed points. Both checks and all four reviews passed. The Controller authorized the commit and finished the Run without operator intervention after approval.

The Run used seven of ten approved ACP requests across six sessions. The Controller measured 120.8 seconds from plan to completion. Provider billing and model call count remain unverified. The isolated installation fingerprint was `f93d521117680eb83bf533c4e8a405ec3266b88841491c826b6802b221593757`.

The disposable Integration Branch contains exactly one ticket commit, `aa471003d91474568eac02d355e36526fabf347b`. All 17 independent acceptance checks passed, including the three external #39 behavior cases, the authorized parent and scope, and tree identity against all four review results. The checkout was clean and had no remote.

This repeat verifies autonomous delivery in the isolated OpenCode profile. The separate real-host control exercise verifies confirmed pause, resume and cancellation. The offline test `test_cancellation_keeps_edits_without_resuming` verifies that cancellation preserves unfinished edits. The live cancellation fixture did not edit source files, so it provides process-stop evidence.

### Shared workflow evidence

The standalone Codex implementation of the Controller used both independent review axes. Reviewers reproduced a required defect where an authorized commit on another branch could count as integrated. The standalone implementation fixed the shared integration guard and added `test_commit_on_other_branch_does_not_count_as_integrated`. Follow-up review confirmed that the CLI rejected the wrong-branch commit. The reviewed implementation remained in the working tree. This establishes standalone implementation and correction in Codex. The standalone OpenCode entry exercise remains unverified.

The supervised test `test_required_ticket_correction_reuses_worker_and_reviews_fresh` drives a disposable ticket from a required finding through correction by the same Worker and two fresh review sessions at the revised fixed point. The live OpenCode delivery repeat verifies the same workflow through successful commit and final review.

### Candidate handoff

Install the four sibling skill directories from the pinned candidate package outside the evaluation checkout. The package contains `agent-loop`, `implement`, `tdd` and `code-review`. Its installation fingerprint matches the successful live delivery repeat. Use the [Controller CLI contract](../../skills/agent-loop/references/controller.md) with the separately approved OpenCode verification profile.

### Matched sequential comparison for #51

The [#51 evaluation](https://github.com/sokolov-r-u/agent-skills/issues/51) reused the pinned #39 A/B/C seed, synthetic tracker, independent grader and role assignments. The first attempt stopped on an invalid review report; the corrected review contract specifies field types and rejects invalid evidence with field-specific errors. A later attempt integrated A and B but exposed a README doctest wrapper mismatch.

With the corrected wrapper, the pinned Controller delivered all three tickets on OpenCode 2.6.7. Both independent review axes accepted each ticket and the final tree, and all 17 external checks passed. The tracker and installation were unchanged. This is one exploratory comparison; the bootstrap control recovered from a provider interruption, so the pair does not establish a general time or cost advantage.

A subsequent recovery-status fix preserved the blocker in interruption history without leaving it on an integrated ticket. It passed independent code review and the 59-test offline suite; it was not installed for the completed live comparison. The synthetic result does not verify the real-tracker execution path.
