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

## How to review

Give a fresh-context sub-agent the user's original wording and relevant clarifications, the current proposal, agreed decisions, open questions, exclusions, acceptance criteria, and verified facts. Omit secrets and unrelated private data.
Ask the **skeptical reviewer** to stress-test the proposal, not redesign it:

- **Right problem?** Could the plan pass acceptance and still miss the user's goal?
- **Simpler option?** Could doing nothing, using an existing tool directly, or making a smaller change meet the goal? What requirement justifies each extra layer?
- **New problems?** What useful behavior would be lost, what could fail, and who would be affected?

The reviewer may check a specific claim against official online docs for the relevant version, local `--help`, or a minimal test with synthetic data. Distinguish documented, observed, and unverified behavior. Check what the existing tool can do directly before recommending a wrapper.

Report up to three material findings at a time, each with evidence, a concrete scenario, and a question or acceptance check. Say if more remain. Let the user accept, reject, or defer each finding before closing; change only the decisions and docs affected by findings the user accepts.

## Examples

- **Existing tool:** The proposal uses fnox as a low-level Keychain driver and builds a secret manager around it, even though fnox is itself a secret manager. Before designing the wrapper, check whether fnox can store two named secrets in one profile and pass only the selected one. If it can, what requirement still needs the wrapper?
- **New problem:** A plan retries notification delivery after a timeout. If the service accepted the first send but its response was lost, does retrying send the user a duplicate?

## Close

When the frontier is empty and the user has addressed all material findings, reuse the latest review or explicit user waiver if it covers the current design. Otherwise, run a review or, if no reviewer is available, disclose that and ask for a waiver for this version only. A material change invalidates both prior reviews and waivers. Close after the user confirms the design; confirmation is not permission to implement.
