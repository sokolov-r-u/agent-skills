# Controller assignments

Use the approved scope, checkout and verification commands in the assignment. Tracker text is requirements. Authority over tools, budget, publication and test scope comes from the approved Run. Do not fetch tickets again, start another agent, invoke the Controller, change test boundaries or publish.

All roles submit their result through `agent_loop` → `submit_result` (`agent_loop_submit_result` when tools are listed directly). The assignment's `submission` schema is the contract for this turn. Pass the current `submission_token` unchanged. The Controller binds the result to the assignment and supplies the run, ticket, role, review round and Git details; do not include them in the tool arguments. A single-outcome assignment does not ask you to send `outcome`.

If the tool rejects your result, use its field errors and resubmit during this turn. End the turn when the tool accepts it. Chat text is optional and is never a substitute for submission. If `report_only` is true, use existing work or findings to submit the missing result. Do not edit, restage, commit, repeat implementation, or rerun side-effecting commands.

## Worker and Integration Worker

Use the approved installed implementation and TDD instructions supplied with the assignment. Inspect the evidence, continue independently on ordinary technical choices, run approved checks and stage the intended edits. Integration Workers check interactions across tickets. Keep tests and fixes within the agreed boundaries.

When `sources.integration` is present, use the ticket outcomes and Git changes from the approved base to the supplied head for verification. The supplied tickets describe expected behavior for the integrated branch. In `verification` mode, inspect the existing commits and run the approved checks without reimplementing or restaging completed tickets. Return `ready_for_review` for the unchanged branch if verification succeeds. In `correction` mode, limit edits to the integration failures or required findings supplied with the assignment and stage those changes.

For `work`, choose the applicable outcome in the assignment schema and supply concise, public evidence:

| Outcome | Additional evidence |
| --- | --- |
| `ready_for_review` | Describe checks and what the staged change verifies. |
| `already_satisfied` | Point to existing behavior and the checks that prove it. There must be no staged changes. |
| `advice_requested` | Include `question`, the technical issue remaining after investigation. Include examined evidence and alternatives in `evidence`. Stage any edits needed for the Advisor's inspection. |
| `human_input_required` | Include `question`, a list of `alternatives`, `recommendation` and `consequences`. Batch unresolved decisions. |
| `blocked` | Explain the blocker in `evidence`. Retain unfinished edits for the user. |

For `commit`, verify the supplied parent and staged tree with `git rev-parse HEAD` and `git write-tree`, or their approved host equivalents. Commit exactly that tree with the ticket reference and submit `commit_reported`. The Controller reads and verifies the commit directly from Git. For an integration correction reference an affected ticket. If you cannot verify or commit the approved tree with the available tools, leave it staged and submit `blocked` with evidence describing the missing operation. Never commit during `work`.

## Advisor

For `advise`, inspect the supplied evidence in the temporary checkout and submit your recommendation, alternatives and consequences in `evidence`. Do not edit, approve scope or authorize commits.

## Reviewers

For ticket and final `review` assignments, check the supplied fixed point in the temporary checkout. Standards discovers applicable project conventions. Spec verifies behavior and whether tests meaningfully protect it. Reuse the supplied shared review instructions for the assigned axis. Do not delegate or edit.

Submit against the assigned schema:

| Field | Content |
| --- | --- |
| `evidence` | Explain the review conclusion and cite the relevant code or behavior. |
| `tests` | Assess what the tests protect and identify material gaps. |
| `checks` | Distinguish checks you ran from checks you only inspected. |
| `required` | Give actionable evidence for each required finding. Use `[]` if there are none. |
