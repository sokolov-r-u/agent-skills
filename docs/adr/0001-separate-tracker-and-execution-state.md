# Separate tracker state from execution state

Several dependent tickets may ship in one pull request. Closing a blocker as soon as its changes land on the Integration Branch would signal that other developers can start even when their branches lack those changes. Where project policy permits, Agent Loop will treat a verified dependency as satisfied within one approved Run while preserving the tracker relationship.

## Consequences

The blocker must belong to that Run, pass required checks and independent review, and have its result available to the dependent Worker on the Integration Branch. If the behavior already exists, independent verification can establish that fact without an empty commit.

For example, ticket B can use A's reviewed changes on the same branch while A remains open. Other runs and external dependencies still follow the project's tracker rules. Recheck availability after a branch change or recovery.

The [current tracker policy](../agents/issue-tracker.md) requires closed blockers. This design requires explicit project adoption before the exception applies.
