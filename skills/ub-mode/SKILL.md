---
name: ub-mode
description: Guide substantial software changes through architecture analysis, behavior-first testing, and incremental refactoring. Use when asked for ub-mode or for a verified redesign that changes a domain rule, component boundary, or persistent state.
---

# ub-mode

Adapted from Robert C. Martin's ub-mode. See [UPSTREAM.md](UPSTREAM.md) and [LICENSE](LICENSE).

## First make it work

- Trace a representative scenario through the actual entry point, domain logic, and storage or integration boundary. Identify the failing behavior or changed requirement and the contracts that callers rely on.
- For architecture work, locate the owner of the business rule and the source of truth for mutable state. Validate external data at its boundary and use domain types where they prevent invalid states. Check retries, partial failures, and concurrent writers where they affect the outcome.
- If the design changes a public contract, persisted data, or component ownership, compare plausible designs in terms of migration, compatibility, and reversibility. Follow the project's decision process before implementing a material architecture change. When that decision changes a spec, update the affected requirement and acceptance criteria within the authorized scope.
- For a bug or feature, write a focused behavioral test and confirm it fails for the expected reason where practical. For refactoring, establish a passing baseline and add a characterization test where an important contract lacks coverage. Exercise the normal entry point and assert an observable outcome.
- Deliver the smallest end-to-end slice that verifies the design. Keep the existing path usable through a staged migration when callers or stored data require it.

## Then make it right

- Reproduce failures and fix their cause. Split structural edits into small steps and rerun the relevant behavioral checks after each step.
- Look for the same business decision in multiple places. Consolidate it when those callers share the rule and should evolve together.
- Use project-supported tooling for the language and test runner. Crapper can flag complex or weakly covered functions, Dryer can flag structural similarity, and Mutator can check whether targeted tests detect injected changes. Use scores to guide inspection. Review equivalent mutants and avoid widening the change to improve a metric. If a tool is unavailable, use applicable project checks and report what remains unmeasured.

## Follow practice

- Record the design decision, compatibility implications, and checks actually run. For separately verifiable commits, state why each change was made and how it was checked.
- Follow project rules and user authorization for commits, pushes, and worktree cleanup.

## Example

A job can be recorded twice when a request is retried after a timeout. Trace the retry through the API and persistence layer. Establish the current response and reproduce the duplicate with a focused test. Compare deduplication at the caller with enforcement at the state owner, including how existing records would migrate. After the design decision, implement one request path and verify that both the initial request and its retry produce the documented response with a single stored job.
