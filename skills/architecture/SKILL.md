---
name: architecture
description: >-
  Evaluate or implement substantial architecture changes involving domain rules, component boundaries, public contracts, or persistent state. Use for explicit design or redesign requests. Local fixes within an established design belong to the existing implementation workflow.
---

# Architecture

1. Trace a representative scenario through its real entry point, domain logic, and storage or integration boundary. Identify the requirement, the owner of the business rule, and the source of truth for mutable state.
2. Model the data before changing the logic. Parse external values at the boundary, use domain types where they prevent invalid states, and isolate decisions from side effects where that makes the code easier to verify. Minimize shared mutable state and assign a clear writer where it is necessary. Check retries, partial failures, idempotency, and concurrent writes when they can affect the outcome.
3. Compare plausible designs against existing contracts, stored data, migration cost, and reversibility. If repeated fixes fail under the same assumption, state that assumption and check whether it explains the failure before trying another fix. Keep architecture decisions within the project's decision process.
4. When implementation is in scope, update affected specifications and acceptance criteria as needed. Plan the smallest end-to-end slice that tests the design and preserve compatibility during a staged migration where callers or stored data require it.

Example: Before moving job deduplication to storage, trace a timed-out request and its retry, identify who owns the deduplication key, and compare the migration and rollback implications. Verify one request path before moving the rest.
