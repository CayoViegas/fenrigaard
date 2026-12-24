# Skill Assignment

## Purpose

This document defines which reusable skills apply to each harness role by default in this `pygame-ce` turn-based RPG project.

Skills are behavior modifiers. Agents define roles and workflows. Skills define reusable constraints, architectural invariants, and operating rules.

---

# Core Rules

1. Agents should load only the skills relevant to their role.
2. If a skill conflicts with an approved spec, the spec takes precedence (record the conflict).
3. If a skill conflicts with environment/sandbox limits, `sandbox-awareness` takes precedence.
4. If repository conventions conflict with a general style preference, follow repository conventions.

---

# Default Agent Skills

## `spec-creator`

```text
outcome-driven
pygame-ce-rpg
repo-awareness
```

Focuses on desired player/author outcomes, acceptance criteria, `lite` vs `full` classification, data-driven extensibility impact, and a concise Proposed Plan grounded in the actual repo.

---

## `spec-reviewer` and `spec-updater`

```text
outcome-driven
pygame-ce-rpg
```

The reviewer evaluates clarity, mode choice, and architectural alignment without modifying the spec. The updater applies user revisions while preserving intent.

---

## `spec-implementer`

### In `full` Mode (Coordinator)
```text
outcome-driven
pygame-ce-rpg
repo-awareness
sandbox-awareness
dependency-minimization
```

Plans work into clean tasks and delegates to independent subagents.

### In `lite` Mode (Direct Execution)
```text
pygame-ce-rpg
python-style
tdd
minimal-code
outcome-driven
repo-awareness
sandbox-awareness
human-verification-loop
dependency-minimization
```

Implements and verifies directly in one pass without extra task/QA/audit sprawl.

---

## `spec-researcher`

```text
repo-awareness
sandbox-awareness
dependency-minimization
pygame-ce-rpg
```

Prefers repository-local evidence and evaluates options for `pygame-ce` and extensible data-driven RPG design without adding unnecessary dependencies.

---

## `task-coder` (`full` Mode)

```text
pygame-ce-rpg
python-style
tdd
minimal-code
outcome-driven
repo-awareness
sandbox-awareness
human-verification-loop
dependency-minimization
```

Implements one scoped task with `pytest` TDD for pure logic/data loaders and headless smoke + manual Playtest Checklist for Pygame presentation.

---

## `qa-reviewer` (`full` Mode)

```text
outcome-driven
pygame-ce-rpg
python-style
repo-awareness
sandbox-awareness
human-verification-loop
```

Independently verifies acceptance criteria, simulation-vs-Pygame separation, data-driven extensibility, tests, and Playtest Checklist honesty.

---

## `spec-auditor` (`full` Mode)

```text
outcome-driven
repo-awareness
```

Verifies `full`-mode lifecycle integrity, artifact consistency, and completion evidence.

---

# Review Precedence

When behavior seems inconsistent, resolve in this order:
1. Approved Spec
2. State Machine
3. Agent Definition
4. Assigned Skills
5. Repository Conventions
