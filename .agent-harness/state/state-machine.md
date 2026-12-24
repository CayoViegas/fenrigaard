# State Machine

## Purpose

This document defines the lifecycle of artifacts managed by the harness across both `lite` and `full` execution modes.

Agents may only transition artifacts according to the rules defined here so work remains traceable, reviewable, and proportionate to task complexity.

---

# Core Principles

1. The approved spec is the source of truth.
2. Agents may not expand scope without user approval.
3. Completion requires honest verification (automated `pytest` for pure logic; headless smoke test and/or manual playtest checklist for Pygame visuals/UI/input).
4. In `full` mode, no worker agent may independently QA or audit its own direct output.
5. In `lite` mode, overhead is minimized: the spec itself holds the brief plan and the final delivery/verification record.

---

# Artifact Types

## Always Used (`lite` and `full`)
- **Spec**: `tooling/agent-harness/specs/spec-<id>-<slug>.md`

## Used in `full` Mode (and optionally on request)
- **Plan**: `tooling/agent-harness/plans/plan-<id>-<slug>.md`
- **Task**: `tooling/agent-harness/tasks/task-<id>-<slug>.md`
- **Research**: `tooling/agent-harness/research/research-<id>-<slug>.md`
- **QA Review**: `tooling/agent-harness/qa/qa-task-<id>-<slug>.md` (or `qa-spec-<id>-<slug>.md`)
- **Audit**: `tooling/agent-harness/audits/audit-spec-<id>-<slug>.md`
- **Completion Report**: `tooling/agent-harness/completion/completion-<id>-<slug>.md`

---

# Spec Lifecycle

## States

```text
Draft
Approved
In Progress
QA           (full mode only)
Complete
Blocked
Cancelled
```

## State Transitions (`lite` Mode)

```text
Draft
 ├─> Approved     (explicit user approval)
 ├─> Cancelled
 └─> Draft        (updates via update-spec)

Approved
 ├─> In Progress
 ├─> Blocked
 └─> Cancelled

In Progress
 ├─> Complete     (delivery & verification recorded in spec)
 ├─> Blocked
 └─> Cancelled

Blocked
 ├─> In Progress
 └─> Cancelled
```

## State Transitions (`full` Mode)

```text
Draft
 ├─> Approved     (explicit user approval)
 ├─> Cancelled
 └─> Draft        (updates via update-spec)

Approved
 ├─> In Progress
 ├─> Blocked
 └─> Cancelled

In Progress
 ├─> QA
 ├─> Blocked
 └─> Cancelled

QA
 ├─> Complete     (all task QA passed + spec-auditor passed + completion report written)
 ├─> In Progress
 └─> Blocked

Blocked
 ├─> In Progress
 └─> Cancelled
```

`Complete` and `Cancelled` are terminal states.

## Ownership

| State       | `lite` Responsible Agent | `full` Responsible Agent |
| ----------- | ------------------------ | ------------------------ |
| Draft       | spec-creator / spec-updater | spec-creator / spec-updater |
| Approved    | spec-creator             | spec-creator             |
| In Progress | spec-implementer (direct)| spec-implementer (orchestrator) |
| QA          | *(skipped in lite)*      | qa-reviewer              |
| Complete    | spec-implementer (direct)| spec-auditor → spec-implementer |
| Blocked     | spec-implementer         | spec-implementer         |

---

# Task Lifecycle (`full` Mode)

## States

```text
Todo
In Progress
QA
Complete
Blocked
Cancelled
```

## State Transitions

```text
Todo
 ├─> In Progress
 └─> Cancelled

In Progress
 ├─> QA
 ├─> Blocked
 └─> Cancelled

QA
 ├─> Complete
 ├─> In Progress  (QA rejection -> returned to task-coder)
 └─> Blocked

Blocked
 ├─> In Progress
 └─> Cancelled
```

## Ownership

| State       | Responsible Agent |
| ----------- | ----------------- |
| Todo        | spec-implementer  |
| In Progress | task-coder        |
| QA          | qa-reviewer       |
| Complete    | qa-reviewer       |
| Blocked     | spec-implementer  |

---

# Research Lifecycle

## States

```text
Requested -> In Progress -> Complete
                         -> Superseded
```

- `Requested` / `Superseded`: `spec-implementer`
- `In Progress` / `Complete`: `spec-researcher`

---

# Completion Rules

## `lite` Spec Complete
- Acceptance criteria are satisfied.
- Pure game logic changes are covered by passing `pytest` tests.
- Pygame/UI/visual changes have a headless smoke check (when applicable) and a concrete manual Playtest Checklist recorded in the spec.
- `## Delivery & Verification` section is written in the spec file.

## `full` Task Complete
- Acceptance criteria are satisfied.
- Required tests/checks pass (honestly distinguishing automated vs. user playtest verification).
- Independent `qa-reviewer` passes the task.

## `full` Spec Complete
- All tasks are `Complete`.
- All task QA reviews pass.
- Independent `spec-auditor` passes the spec.
- Completion report exists and references the QA and audit artifacts.

---

# Failure & Blocking Rules

- In `full` mode, `qa-reviewer` may reject any task (`QA -> In Progress`); `task-coder` resolves findings against the original task artifact.
- Any agent may mark work `Blocked` with:
  - Reason for blockage
  - Recommended next action
  - Required owner
- Blocked work may not be marked `Complete`.

---

# Parallel Work (`full` Mode)

Tasks may execute in parallel via `invoke_subagent` only when:
- They do not depend on each other.
- They do not modify the same files.
- They do not require the same unresolved research.
