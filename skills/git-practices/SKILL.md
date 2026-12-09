---
name: git-practices
description: >-
  Preserve repository changes in reviewable commits and publish a working branch as a draft pull request. Use for commit preparation, implementation handoff, pull request updates, and cleanup of a completed temporary Git worktree.
---

# Git Practices

1. Inspect the diff and stage the task's files. Group independently verifiable changes into coherent commits. Record why each change was made and how it was verified.
2. By default, finish authorized repository implementation work by pushing the working branch and creating a draft PR. If a PR already exists for the branch, push the new commits to that branch and update its description when the scope or verification changes. Follow the repository's base-branch and publishing conventions. Honor explicit local-only, analysis-only, or deferred-publication instructions.
3. When creating a draft or ready PR, resolve the login authenticated by the client and host that will create the PR. For GitHub CLI, use `gh api --hostname HOST user --jq .login` with the PR repository's host. Add `Review: @github-login` to the PR description with that resolved login. Skip the mention if the login cannot be verified. Preserve existing mentions on PR updates.
4. Verify that the remote branch contains the intended commit and that the PR shows the correct head and base. Report the PR link, the verification performed, and any verification still pending. Leave readiness and merge decisions to the project workflow.
5. After publication is verified, clean up a task-created temporary worktree when it has no needed uncommitted or untracked files and no active work depends on it. Use normal Git worktree removal and retain the working branch for another iteration.

Example: After pushing a follow-up fix, confirm that the existing draft PR points at the new commit. Remove the clean temporary checkout once it is idle. A later iteration can recreate a worktree from the published branch.
