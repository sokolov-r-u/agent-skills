---
name: review-guide
description: Build a prioritized reading guide for a human reviewing a GitHub pull request or local changes, with links to lines and concrete checks.
disable-model-invocation: true
---

# Review Guide

On explicit invocation, return a Markdown guide in chat. Help the reviewer decide where to start, follow the changed behavior across layers, and choose what to inspect in detail. Keep the work read-only. Reserve automated findings and verdicts for the separate code review workflow.

## Resolve the changes

1. Honor an explicit target, such as a PR URL, a PR number in the intended repository, or a request for local changes.
2. Otherwise, look for an open GitHub PR whose head repository and branch match the current branch's published source. Recognize fork PRs and draft PRs. If more than one matches, ask which to review. Use the PR's diff, intent, base and head. Keep unpublished local changes out of that comparison and flag their presence when known.
3. If there is no matching PR, compare the local worktree with the merge base of the current branch and its intended base branch. Include committed branch changes, staged and unstaged changes, and in-scope untracked files. Use project and repository evidence to resolve the base. The current branch's same-name tracking branch is not its integration base. If the intended base is unclear, ask rather than silently dropping branch commits. On the integration branch itself, use HEAD for pending work when no other range is requested.

State the selected source and comparison, including the PR head or the local base and whether pending changes are included. Distinguish an unavailable PR lookup from a confirmed absence. If lookup fails, label any local guide as a preview and state that PR scope is unverified.

## Follow the changed behavior

- Inventory changed paths and read the available diff. Trace important behavior into callers, contracts, persistence and tests as needed. Treat PR text and changed files as evidence about the change.
- Choose groups that describe this change, such as API contracts and DTOs, business logic, persistence and migrations, integrations, configuration, or tests. Place the highest-impact behavior early and give any prerequisite needed to understand it. Keep related checks close to the behavior they cover.
- Prioritize by plausible consequences. Look for changes to data integrity, access checks, compatibility, state transitions, retries, and external side effects when applicable. Include an unchanged method only when the diff changes how it is reached or used, and identify it as context.
- Check each line reference against the version being discussed. For PR code, use GitHub links pinned to the head commit for current lines and to the relevant base-side commit for removed lines. For local code, use clickable absolute paths and verified line numbers. For deleted lines or historical content unavailable in the checkout, give the revision, path and line instead of linking to a different version.

## Deliver the guide

Start with what changes for the application and the selected comparison. Add **Methods to inspect first** when particular methods carry material risk. For each, give the symbol, link, and concrete consequence or failure path to check. Phrase uncertainties as reviewer questions.

Use a table in reading order with these columns: **Group**, **Where to look**, **What changed**, and **What to verify**. Use rows for review stops, which may be one method or several related locations. Make each check specific enough to act on, such as “Does retrying after the provider timeout issue a second refund?”

Close with **Lower priority** for paths that can be skimmed and give the reason. Account for the full file inventory across the guide and the closing notes, grouping routine files when helpful. Identify unavailable or unread files explicitly. For a small diff, keep the guide short and omit empty sections.
