---
name: pr
description: "Push a ready branch and create or update its pull request. Use for explicit PR requests, PR updates, or drafting a PR description."
metadata:
  credits:
    skill: show-me
    author: Dex Horthy
    organisation: Humanlayer
    url: "https://github.com/humanlayer/skills/blob/main/plugins/show-me/skills/show-me/SKILL.md"
---

# Publish a pull request

Invoking this skill with no arguments requests publication of the current branch. If the user asks for only the description, prepare the draft using the template below and leave the remote unchanged.

Before committing or pushing, verify the intended PR branch is checked out in the Git worktree you will use. Do not publish from `main`, the default branch, the target base, or a detached HEAD. If the task branch is checked out in another worktree, tell the user its path and branch and continue there. If the changes are in the wrong checkout, get approval for the destination and exact diff before creating or switching to a task branch and transferring the changes. Transfer in a separate worktree, verify the result matches the approved diff before committing, and report what remains in the untouched source checkout.

1. Inspect the repository, current branch, working tree, and target base. Follow the project's publishing conventions. Identify the commits and pending changes intended for publication. Look for an open PR with the same head repository and branch. Reuse its base unless the user requested a different one. Resolve any ambiguity about the destination or publication scope before proceeding. Inspect the staged diff before each commit and commit only the intended changes, using one or more coherent commits. Preserve unrelated staged and unstaged changes and report their presence.
2. Recheck the checked-out branch, then push only that branch's intended commits to the target remote without force. Create a PR if none is open for the branch. Otherwise, update the existing PR through the push. Update the description if the scope, evidence, or merge risk changed. When the branch is already published and the description is current, return the existing PR. Follow the requested draft or ready status and project rules. Keep a PR with unresolved required findings or incomplete mandatory checks in draft and report what remains.
3. If publication of unresolved review findings is requested, post them as open discussions on the current diff. Reuse existing discussions and resolve a finding only after verifying its fix.
4. Verify the remote branch tip and the PR's head and base. Report the PR URL, status, checks performed, and any outstanding verification or findings.
5. After verification, remove a temporary worktree created for this task only when it is clean, has no needed local files, and is no longer needed for active work. Use normal worktree removal and retain both the local branch and the remote PR branch.

## PR description

Use this template for writing the PR body. Include only evidence that was actually collected and identify any verification gap:

```markdown
## Summary

<diagram, diff-sketch, or tree>

## Evidence

- **Before:** <screenshot/output/failing test run>
  **After:** <screenshot/output/passing test run>

## Merge Danger

**Door:** <one-way or two-way>

<optional: description>

**Blast Radius:** <one-word description>

<optional: potential ramifications of merge>
```

## Sections

Skip all preambles and keep prose brief. Use the user's domain language from `GLOSSARY.md`.

### Summary

Pick the smallest view that makes the key point clear.

- Show logic or an algorithm as pseudocode:

```text
on(save)
  if content is unchanged
    return cached result
  write new content
  return fresh result
```

- Show runtime control flow as a call tree:

```text
submitForm
  createSession
    persistPrompt
    launchAgent
  navigateToSession
```

- Show UI structure as a component tree, including state and module boundaries that matter:

```text
<SessionPage> (apps/example/src/routes/session.tsx)
  useSessionEvents()
  <SessionToolbar>
    <RunSkillButton> (packages/ui)
```

- Show file responsibility or a broad refactor as a shallow file tree:

```text
src/
├── commands/       # parses user actions
├── sessions/       # owns session state
└── transport/      # sends API requests
```

- Show component interaction, control flow, or data flow with Mermaid:

```mermaid
sequenceDiagram
    participant User
    participant UI
    participant Daemon
    User->>UI: choose command
    UI->>Daemon: send expanded prompt
    Daemon-->>UI: stream result
```

- Use `diff` when the point is what changes and the surrounding shape already exists. Match the diff shape to the topic.

For a component change:

```diff
 <SessionPage>
   useSessionEvents()
   <SessionToolbar>
+    <RunSkillButton />
   <SessionTimeline>
+    <SkillResultCard />
```

For a file-layout change:

```diff
 src/
 ├── commands/
+│   └── show-me.ts       # expands the slash command
 ├── sessions/
-└── transport.ts
+└── transport/
+    ├── client.ts
+    └── stream.ts
```

For a call-tree or call-stack change:

```diff
 submitForm
   createSession
     persistPrompt
+    expandSkillMention
     launchAgent
-  navigateToSession
+  navigateToSession
+    subscribeToEvents
```

For a state or control-flow change:

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
+  invalidate cache
```

- Show the whole block when most of it is new, when omitted context would hide ownership or order, or when the user needs a copyable target shape:

```ts
function expandSkill(command: string): string {
  const skillName = command.slice(1);
  return `use the ${skillName} skill`;
}
```

#### Guidance

Place each visual next to the short text it supports. Keep only the calls, files, props, states, and boundaries needed to answer the user's current question or the options to resolve the current discussion point.

You may use one of these, you may use several, it is unlikely you will use all of them. Use your judgement and don't overwhelm the user.

### Evidence

Concrete evidence that the change works. Show a before and after.

Screenshots are S-tier - when the environment is set up for it and the change is visual.

Execution-based evidence is A-tier. Test results, console output. Show the exact test that now fails and passes, using pseudocode.

### Merge Danger

Describe whether it's a one-way or two-way door. You can walk back through two-way doors, but not one-way doors. A PR that is cheap to roll back is lower risk. Changes that involve destructive actions or hard-to-reverse decisions are one-way doors.

The blast radius is the potential impact or scope of the changes introduced by this PR. Consider all possibilities. Examples are layout shift, breakages for consumers, mobile responsiveness, etc.
