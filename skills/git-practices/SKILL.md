---
name: git-practices
description: >-
  Preserve repository changes in reviewable commits and publish a working branch as a pull request. Use for commit preparation, implementation handoff, pull request updates, and cleanup of a completed temporary Git worktree.
---

# Git Practices

1. Inspect the diff and stage the task's files. Group independently verifiable changes into coherent commits. Record why each change was made and how it was verified.
2. By default, finish authorized repository implementation work by pushing the working branch and creating a draft PR. Use the draft or ready status specified by the user, project, or calling workflow. If a PR already exists for the branch, push the new commits to that branch and update its description when the scope or verification changes. Include the verification results supplied by the calling workflow. Follow the repository's base-branch and publishing conventions. Honor explicit local-only, analysis-only, or deferred-publication instructions.
3. When creating a draft or ready PR, resolve the login authenticated by the client and host that will create the PR. For GitHub CLI, use `gh api --hostname HOST user --jq .login` with the PR repository's host. Add `Review: @github-login` to the PR description with that resolved login. Skip the mention if the login cannot be verified. Preserve existing mentions on PR updates.
4. If the calling workflow provides unresolved review findings for publication, post each finding once as an open discussion on the latest relevant diff line. When inline placement is unavailable, use a PR comment with a permalink to the relevant code. Include the consequence and remaining fix or decision. Reuse an existing discussion on later passes and resolve it only after verifying the fix.
5. Verify that the remote branch contains the intended commit and that the PR shows the correct head and base. Report the PR link, the verification performed, and any verification still pending. Apply readiness decisions from the calling workflow and follow project rules for merging.
6. After publication is verified, clean up a task-created temporary worktree when it has no needed uncommitted or untracked files and no active work depends on it. Use normal Git worktree removal and retain the working branch for another iteration.

Example: After pushing a follow-up fix, confirm that the existing draft PR points at the new commit. Remove the clean temporary checkout once it is idle. A later iteration can recreate a worktree from the published branch.
