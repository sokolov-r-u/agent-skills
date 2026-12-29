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
