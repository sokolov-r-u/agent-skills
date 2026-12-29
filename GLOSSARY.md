# Agent Skills

This collection defines how agents help people work with software changes.

## Language

**Review Guide**:
A walkthrough of a change that helps a human reviewer understand its behavior and decide where to look more closely. The reviewer makes the final judgment.

### Agent Loop

**Agent Loop**:
A workflow for carrying out a user-approved set of documented tasks under the authority of the developer. The user decides whether to publish the result.

**Run**:
One instance of **Agent Loop**. Pausing and resuming work preserves the identity of the **Run**.

**Execution Plan**:
The agreement with the user about the scope, dependencies, order, resources and limits of a **Run**.

**Run Coordinator**:
The agent who helps the developer approve an **Execution Plan**, communicates exceptions and reports the outcome.

**Controller**:
The authority within a **Run** that assigns approved work, records progress and determines which transitions may proceed.

**Supervisor**:
The bootstrap role that combines Run Coordinator and Controller responsibilities.

**Worker**:
An agent responsible for implementing and verifying an assigned task, including corrections requested during review.

**Advisor**:
An agent that investigates a technical question and recommends a course of action within the approved scope.

**Independent Reviewer**:
An agent who evaluates submitted work against project standards or agreed requirements without taking part in its implementation.

**Final Triage**:
The planned review of outstanding findings and follow-up work after integrated delivery.

**Decision Log**:
The record of consequential choices in a **Run**, their rationale and the work they affect.

**Execution State**:
The progress of a task within one **Run**, independent of its status in the project's issue tracker.

**Integration Branch**:
The branch that brings together the reviewed changes from a **Run** for verification and human review.
