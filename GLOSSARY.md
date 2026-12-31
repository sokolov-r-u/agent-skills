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
The agent who gathers the tasks, agrees an **Execution Plan** with the developer and hands it to the **Controller**. The **Run Coordinator** communicates exceptions and reports the outcome.

**Controller**:
The authority within a **Run** that assigns approved work, records progress and determines which transitions may proceed.

**Supervisor**:
The bootstrap role that combines Run Coordinator and Controller responsibilities.

**Worker**:
An agent responsible for implementing and verifying one assigned task at a time, including corrections requested during review. A **Worker** may carry relevant knowledge across related tasks in the same **Run**.

**Advisor**:
An agent who advises **Workers** on technical questions throughout a **Run**, drawing on earlier consultations and decisions within the approved scope.

**Independent Reviewer**:
An agent assigned to a single review of submitted work against project standards or agreed requirements. Each review starts independently of the implementation discussion and earlier reviewers’ deliberations.

**Final Triage**:
The planned review of outstanding findings and follow-up work after integrated delivery.

**Decision Log**:
The record of consequential choices in a **Run**, their rationale and the work they affect.

**Execution State**:
The progress of a task within one **Run**, independent of its status in the project's issue tracker.

**Integration Branch**:
The branch that brings together the reviewed changes from a **Run** for verification and human review.
