# Upstream

`implement` by Matt Pocock, imported from [mattpocock/skills at `8497ce434abe59d36dc159ef47d46b4f84912c4f`](https://github.com/mattpocock/skills/tree/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/implement).

Source files:

- [`skills/engineering/implement/SKILL.md`](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/implement/SKILL.md)
- [`skills/engineering/implement/agents/openai.yaml`](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/implement/agents/openai.yaml)

The [upstream MIT license](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/LICENSE) is preserved in [LICENSE](LICENSE). The local skill passes the review scope explicitly, adds one follow-up review after fixes, and hands off PR publication to `pr` when requested. It also reads agent briefs when implementing triaged issues, and retains the local conventions for scoping and grouping commits.

For behavior-preserving structural changes, the local skill requires focused checks before and after the edit.

The local supervised mode delegates review dispatch and commit authorization to Agent Loop. The standalone workflow defines when to keep working after progress updates and clarifications and when to pause, without starting Agent Loop. Standalone implementation uses the current checkout without creating a worktree, switching branches, or migrating the session. It verifies the destination and checks for existing changes before editing.
