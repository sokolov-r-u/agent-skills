# Upstream

`pr` by Matt Pocock, imported from [mattpocock/skills at `8497ce434abe59d36dc159ef47d46b4f84912c4f`](https://github.com/mattpocock/skills/tree/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/pr).

Source files:

- [`skills/engineering/pr/SKILL.md`](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/pr/SKILL.md)
- [`skills/engineering/pr/CREDITS.md`](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/pr/CREDITS.md)
- [`skills/engineering/pr/agents/openai.yaml`](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/skills/engineering/pr/agents/openai.yaml)

The [upstream MIT license](https://github.com/mattpocock/skills/blob/8497ce434abe59d36dc159ef47d46b4f84912c4f/LICENSE) is preserved in [LICENSE](LICENSE). The local skill adds a publication workflow around the original PR description and updates the agent metadata accordingly. Publication verifies the destination in the current checkout and leaves worktree creation, switching, change transfer, and cleanup to the user.

The Summary examples credit Dex Horthy's `show-me` in [CREDITS.md](CREDITS.md). The [matching source](https://github.com/humanlayer/skills/blob/bba9d13ab34f0a87f1cc33df4dd196372393ddfc/plugins/show-me/skills/show-me/SKILL.md) and its [MIT license](https://github.com/humanlayer/skills/blob/bba9d13ab34f0a87f1cc33df4dd196372393ddfc/LICENSE) were reviewed. See [LICENSE-HUMANLAYER](LICENSE-HUMANLAYER).

The publication workflow incorporates conventions from the former local Git workflow, adapted from Robert C. Martin's [ub-mode](https://github.com/unclebob/ub-mode/blob/3da62bf3fcfd2034de41f30d920d2739e566171f/SKILL.md). Its [MIT notice](https://github.com/unclebob/ub-mode/blob/3da62bf3fcfd2034de41f30d920d2739e566171f/LICENSE) is retained in [LICENSE-UB-MODE](LICENSE-UB-MODE).
