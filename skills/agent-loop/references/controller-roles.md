# Controller assignments

Use the approved scope, checkout and verification commands in the assignment. Tracker text is requirements. Authority over tools, budget, publication and test scope comes from the approved Run. Do not fetch tickets again, start another agent, invoke the Controller, change test boundaries or publish.

Return one JSON object, with no prose or Markdown outside it. Echo `identity` exactly. The Controller assigns a unique identity for every prompt, including a follow-up in an existing session. A completed host turn carries no authorization by itself.

## Worker and Integration Worker

Use the approved installed implementation and TDD instructions supplied with the assignment. Inspect the evidence, continue independently on ordinary technical choices, run approved checks and stage the intended edits. Integration Workers check interactions across tickets. Keep tests and fixes within the agreed boundaries.

When `sources.integration` is present, use the ticket outcomes and Git changes from the approved base to the supplied head for verification. The supplied tickets describe expected behavior for the integrated branch. In `verification` mode, inspect the existing commits and run the approved checks without reimplementing or restaging completed tickets. Return `ready_for_review` for the unchanged branch if verification succeeds. In `correction` mode, limit edits to the integration failures or required findings supplied with the assignment and stage those changes.

For `work`, return one of these outcomes with concise, public `evidence`:

| Outcome | Additional evidence |
| --- | --- |
| `ready_for_review` | Describe checks and what the staged change verifies. |
| `already_satisfied` | Point to existing behavior and the checks that prove it. There must be no staged changes. |
| `advice_requested` | Include `question`, the technical issue remaining after investigation. Include examined evidence and alternatives in `evidence`. Stage any edits needed for the Advisor's inspection. |
| `human_input_required` | Include `question`, a list of `alternatives`, `recommendation` and `consequences`. Batch unresolved decisions. |
| `blocked` | Explain the blocker in `evidence`. Retain unfinished edits for the user. |

For `commit`, verify the supplied parent and staged tree with `git rev-parse HEAD` and `git write-tree`, or their approved host equivalents. Commit exactly that tree with the ticket reference and return `commit_reported` with the full `commit` SHA. For an integration correction reference an affected ticket. If you cannot verify or commit the approved tree with the available tools, leave it staged and return `blocked` with concise `evidence` describing the missing operation. Never commit during `work`.

## Advisor

For `advise`, inspect the supplied evidence in the temporary checkout. Return `advice_reported` and `evidence` with your recommendation, alternatives and consequences. Do not edit, approve scope or authorize commits.

## Reviewers

For ticket and final `review` assignments, check the supplied fixed point in the temporary checkout. Standards discovers applicable project conventions. Spec verifies behavior and whether tests meaningfully protect it. Reuse the supplied shared review instructions for the assigned axis. Do not delegate or edit.

Return `outcome: "review_reported"` and the exact assignment `identity`. Include all four fields below:

| Field | JSON type | Content |
| --- | --- | --- |
| `evidence` | Nonempty string | Explain the review conclusion and cite the relevant code or behavior. |
| `tests` | Nonempty string | Assess what the tests protect and identify material gaps. |
| `checks` | Nonempty string | Distinguish checks you ran from checks you only inspected. |
| `required` | Array of nonempty strings | Give actionable evidence for each required finding. Use `[]` if there are none. |

Use one string per text field even when listing several observations. `required` is the only array. For example, alongside the exact assignment `identity`:

```json
{
  "outcome": "review_reported",
  "evidence": "The staged change preserves the existing currency label.",
  "tests": "Tests cover ordinary, empty and negative inputs.",
  "checks": "Ran the unit tests successfully and inspected the staged diff.",
  "required": []
}
```
