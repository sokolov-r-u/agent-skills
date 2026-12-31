---
name: grill-me
description: Interview the user about a plan or design, document agreed terms and decisions, and have an independent, skeptical reviewer stress-test the proposal early and after material changes.
disable-model-invocation: true
---

# Grill Me

Load `grilling` and `domain-modeling` using the host's skill mechanism. Use `grilling` for decision rounds and `domain-modeling` to record agreed terms and significant decisions as they settle.

## When to review

- **First review:** Once the problem can be stated in observable terms and a candidate approach has emerged, review before fleshing out the design. Do not wait for an empty frontier or a complete spec.
- **During rounds:** Review again when the goal, MVP boundary, approach, or acceptance criteria materially change. After every two completed rounds, explicitly compare the current draft with the last reviewed one; do not dispatch a reviewer on the round count alone.
- **Before closing:** Once the frontier is empty, check that the final handoff is covered by the latest review. Run a review if none has happened or if a material change is still unreviewed. Do not rerun it on an unchanged design.

## How to review

1. Draft a short handoff with the user's goal, candidate approach, agreed decisions, exclusions, and observable acceptance criteria so far. Distinguish open questions from decisions. Give a fresh-context sub-agent the original user request, relevant user clarifications, the draft handoff, and any relevant facts already checked. Include the user's own wording, not just your summary, and omit secrets and unrelated private data.
2. Assign the sub-agent the role of **skeptical reviewer**. The job is to stress-test the proposal, not rubber-stamp it or redesign it:
   - **Are we solving the right problem?** Compare the design with the user's original goal. Look for lost requirements, a first example mistaken for the whole use case, or a broken implementation that could still pass the acceptance criteria.
   - **Do we need this much solution?** Compare it with doing nothing, using an existing tool directly, or making a smaller change. Ask which requirement justifies each extra layer or mechanism.
   - **What new problems does this introduce?** Look for existing behavior it removes, new failure modes, and concrete costs to users or maintainers. Describe who is affected and under what scenario.

   Return at most three material findings, each with a short quote or reference, a concrete scenario, and a question or acceptance check that would resolve it. Do not invent objections to fill the list. If there are no material findings, say so.
3. Surface material findings before moving on. Reopen only the affected decisions and update the handoff and any affected docs. Do not silently expand scope. If there are no findings, continue with the normal frontier or, if it is empty, ask for final confirmation without adding a review round. If no fresh-context reviewer is available, say the independent check did not run and ask whether to proceed without it; do not present a self-check as independent review.

Example: the draft tests one credential name in Personal and Work, but the stated goal is a store for named secrets. A one-slot-per-profile implementation passes the draft tests. Ask whether two names must coexist in one profile. If yes, add a check that storing and rotating either synthetic value leaves the other retrievable by name. This does not require adding a second real client.

Close only after the user confirms the shared understanding. Confirmation of the design does not authorize implementation.
