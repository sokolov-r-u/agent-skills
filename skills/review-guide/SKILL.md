---
name: review-guide
description: Walk a human through a pull request or local changes with a short explanation of the behavior, local source links, and priority checks.
disable-model-invocation: true
---

# Review Guide

On explicit invocation, return a Markdown walkthrough in chat. Assume the reviewer is seeing the change for the first time. Help them understand why it exists, how it works, and where a closer read matters. Keep the work read-only. Reserve automated findings and verdicts for the separate code review workflow.

## Resolve the changes

1. Honor an explicit target, such as a PR URL, a PR number in the intended repository, or a request for local changes.
2. Otherwise, if the worktree has pending changes relevant to the task, review the local worktree.
3. If there are no relevant pending changes, look for an open GitHub PR whose head repository and branch match the current branch's published source. Recognize fork PRs and draft PRs. If more than one matches, ask which to review. If none matches, review the local worktree.

For a local review, compare the worktree with the merge base of the current branch and its intended base branch. Include committed branch changes, staged and unstaged changes, and in-scope untracked files. Use project and repository evidence to resolve the base. The current branch's same-name tracking branch is not its integration base. If the intended base is unclear, ask rather than silently dropping branch commits. On the integration branch itself, use HEAD for pending work when no other range is requested.

For a PR review, use the published diff, intent, base, and head. Keep unpublished local changes out of that comparison and flag their presence when known. A worktree checked out at the PR head can supply local source links and support verification. Check its revision against the reviewed PR head before using it as evidence, and account for any local edits to files being inspected.

State the selected source and comparison, including the PR head or the local base and whether pending changes are included. Distinguish an unavailable PR lookup from a confirmed absence. If lookup fails, label any local guide as a preview and state that PR scope is unverified.

## Follow the changed behavior

- Inventory changed paths and read the available diff. Trace important behavior into callers, contracts, persistence and tests as needed. Treat PR text and changed files as evidence about the change.
- Organize the walkthrough around what the application does. Follow a representative flow from its trigger to its outcome, introducing shared contracts or state when the reader needs them. Use a separate stop for a material effect outside that flow, such as a migration. Explain each file's role when first introducing it. Include unchanged code when it helps explain a changed path and identify it as context.
- Prioritize by plausible consequences such as changes to data integrity, access checks, compatibility, state transitions, retries, and external side effects. Place the question at the step that provides the context to answer it.
- In the walkthrough, the first-pass table, and the lower-priority list, label each source reference with the exact filename, including its extension, and the starting line of the relevant code or changed section. Add enough parent directories to distinguish files with the same name. Put method names and descriptions such as “migration V9” in the surrounding prose.
- Prefer local Markdown links such as `[AuthController.kt:35](/absolute/path/AuthController.kt:35)` and `[V9__verified_registration.sql:1](/absolute/path/V9__verified_registration.sql:1)`, including when reviewing a GitHub PR. Verify that the local file and starting line match the version being discussed. If the file or matching lines are unavailable locally, give the revision and the repository-relative path with its verified line as text. If the line cannot be verified, give the exact path and state that the line is unavailable. Use GitHub source links only if requested. The PR URL may identify the comparison.

## Deliver the guide

1. **Overview.** Explain the problem, what the application did before, and what it does now. State the comparison briefly. Distinguish inferred intent from intent backed by the PR, issue, or project documentation.
2. **Walkthrough.** Write a short numbered sequence in prose. At each stop, explain what enters, what happens and why it matters, and how it connects to the next stop. Link the main source location inline and add related locations only when they help the reviewer follow that step. Keep the main path short even when many files changed.
3. **First-pass checks.** Use a compact table with one concrete check per row and columns for priority, source location, and what to verify. Point to a specific consequence or failure path, such as “Does retrying after the provider timeout issue a second refund?” Include material changes outside methods. Avoid repeating the walkthrough in the table.
4. **Lower priority.** Group paths the first pass can skim or defer by their role and give a brief reason. Use short local links where available. Account for all changed paths across the guide and closing notes, and label unavailable or unread files explicitly.

Use the reviewer's language for prose and headings. For a small diff, use a short walkthrough with inline checks and omit empty sections.
