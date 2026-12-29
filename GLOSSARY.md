# Agent Skills

This collection defines how agents help people work with software changes.

## Language

**Review Guide**:
A walkthrough of a change that helps a human reviewer understand its behavior and decide where to look more closely. The reviewer makes the final judgment.

### Agent Loop

**Agent Loop**:
A workflow for carrying out a user-approved set of documented tasks under the direction of a **Supervisor**. The user decides whether to publish the result.

**Run**:
One instance of **Agent Loop**. Pausing and resuming work preserves the identity of the **Run**.

**Execution Plan**:
The agreement with the user about the scope, dependencies, order, resources and limits of a **Run**.

**Supervisor**:
The coordinator responsible for the **Execution Plan**, delegated work and decisions within the authority granted by the user.

**Worker**:
An agent responsible for implementing and verifying an assigned task, including corrections requested during review.

**Advisor**:
An agent that investigates a technical question and recommends a course of action to the **Supervisor**.

**Decision Log**:
The record of consequential choices in a **Run**, their rationale and the work they affect.

**Execution State**:
The progress of a task within one **Run**, independent of its status in the project's issue tracker.

**Integration Branch**:
The branch that brings together the reviewed changes from a **Run** for verification and human review.
