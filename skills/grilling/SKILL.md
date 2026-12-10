---
name: grilling
description: Start project work by checking whether the task is ready and resolving open decisions in rounds. Use at the start of a project task, when asked to stress-test an idea or plan, or when agent-loop finds a decision that needs user input.
---

# Grilling

## Establish what is known

- Read the task and project instructions. Check the relevant code, tests, and existing specification to establish current behavior, the requested change, and the guarantees that still apply. For a defect, identify the reproduction and expected behavior.
- Resolve facts using the repository or other available sources. Use read-only subagents for substantial, self-contained research. Ask for a short synthesis, unresolved points, and links or precise file references. Use the synthesis as a working basis and consult sources for clarifications or consequential claims.
- If the task already specifies the intended outcome and how to verify it, and no material decision is open, skip the interview. Use what the user has already agreed and proceed within the requested scope.

## Resolve decisions in rounds

1. Identify decisions that could change the outcome, scope, guarantees, or acceptance criteria. Track which decisions depend on earlier answers.
2. Before recommending a design choice that affects a public contract, component boundaries, data, or rollout, use [`architecture`](../architecture/SKILL.md) to work through the options.
3. In each round, ask only the questions whose prerequisites are settled. Number them and give a recommendation and brief reason for each. Phrase a clear recommendation as a choice the user can accept or revise. Where another viable option would materially change the outcome, explain the trade-off.
4. Wait for the user's answers. Keep unanswered decisions open and use confirmed answers to determine the next round. Ask for clarification when an answer could be read in materially different ways.

## Record the outcome and continue

- Record the agreed behavior and its scope in the project's usual issue, task file, or conversation. Define observable acceptance criteria and name the automated test or manual check for each. Include a regression check for a defect.
- If the user asked to work through an idea or define a spec, deliver that outcome. For an authorized implementation that needs a fuller workflow, hand the agreed outcome and prior decisions to [`agent-loop`](../agent-loop/SKILL.md). A clear, small task can continue with the relevant workflow directly. Follow project and user instructions for implementation approval.

Example: Ask whether an offline draft should appear on the user's other devices, with a recommendation and reason. If the user chooses synchronization, settle conflict behavior in a later round. If they choose to keep drafts local, record that decision and verify that a draft survives restarting on the same device without appearing on another.
