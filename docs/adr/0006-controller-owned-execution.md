# Give the Controller ownership of routine Run execution

[Issue #49](https://github.com/sokolov-r-u/agent-skills/issues/49) supersedes the execution responsibilities in [ADR 0002](0002-hybrid-agent-and-script-architecture.md) and [ADR 0003](0003-centralize-subagent-orchestration.md). Those decisions kept routine Git checks deterministic and prevented nested delegation in the verified bootstrap. The Controller now owns dispatch and the state machine so the Run Coordinator can handle approvals and exceptions without spending model turns on routine transitions.

The Controller seeks execution through a replaceable host adapter. It validates reports and tracks scope, evidence and resource limits. The Run Coordinator presents the plan, relays material exceptions and obtains fresh approval when needed. Workers implement and report. Advisors recommend. Independent Standards and Spec reviewers evaluate the same submitted tree. The Controller alone authorizes a reviewed tree and validates the resulting commit.

All assignment results use an operation-specific contract shared by schema generation and Python validation. The OpenCode ACP adapter exposes that contract through the local `submit_result` MCP tool. A fresh token binds each submission to its assignment even when the Worker session is reused. The contract is independent of the transport, and assistant text is not a control channel. A missing result permits a bounded report-only retry when Git evidence makes it safe; a completed commit is reconciled from Git rather than repeated.

The offline candidate uses explicit Run controls. [Issue #39](https://github.com/sokolov-r-u/agent-skills/issues/39#issuecomment-8164452783) ruled out the tested tab-attachment mechanism. Live support requires separate host verification. Shared Advisor sessions and Final Triage remain planned. Preserve the verified bootstrap installation for ordinary use during migration.

[ADR 0001](0001-separate-tracker-and-execution-state.md) continues to govern tracker separation. [ADR 0004](0004-store-run-state-in-git-common-directory.md) continues to govern local state.
