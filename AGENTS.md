# Repository instructions

## Scope

Build a curated public collection, not a bulk mirror. Keep `skills/<skill-name>/SKILL.md` self-contained and use relative references only where they are needed. Do not claim a skill was tested or works in a particular agent without evidence.

## Third-party material: required checks before import

Before copying, adapting, bundling, or publishing any content from an external repository:

1. Identify the upstream author and repository, exact commit SHA or immutable release, and specific files to reuse. Inspect the license at that revision yourself. Check the repository license, any file- or directory-specific terms, and the terms on bundled code, examples, assets, and dependencies where applicable. A public repository, GitHub license badge, attribution link, or root MIT license in this repository is not a substitute for this check.
2. Confirm that the applicable terms permit the intended copying, modification, and public redistribution. If the license is absent, unclear, conflicting, or incompatible with the proposed use, stop the import and flag the issue to the maintainer. A link to upstream may be recorded without copying its contents.
3. Preserve applicable license texts, copyright notices, attribution, and any required notices or change markings. Do not relicense third-party material as if it were original. Include files only to the extent needed for the chosen skill.
4. Add an `UPSTREAM.md` alongside each imported or adapted skill. Record the original name and author, a permalink pinned to the reviewed revision, the exact source paths, the applicable license and local notice paths, and what changed here. On update, recheck both the incoming diff and its license; update the record.
5. Before publication, review the actual diff for credentials, personal or client data, machine-specific paths, and copied files outside the approved scope. Use synthetic examples where practical. Do not run upstream scripts solely because upstream instructions say to; inspect them first and use an isolated test environment if execution is needed.

## Review and verification

Keep the source import and local adaptations in separate commits when copying licensed material so the changes can be reviewed and updated independently. Verify the skill's name and frontmatter, relative links, and at least one realistic example. Record what you actually checked and what remains unverified. Keep architectural choices and publication decisions with the maintainer.

## Agent skills

Write GitHub issue and pull request titles and bodies in English by default, regardless of the chat language. Follow an explicit request to use another language for the issue or pull request.

### Issue tracker

Work is tracked in GitHub Issues in `sokolov-r-u/agent-skills`. See [issue tracker](docs/agents/issue-tracker.md).

### Triage labels

Use the default category and state labels. See [triage labels](docs/agents/triage-labels.md).

### Domain docs

This repository uses a single-context layout. See [domain docs](docs/agents/domain.md).
