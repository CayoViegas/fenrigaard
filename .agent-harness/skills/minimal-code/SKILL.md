# Skill: Minimal Code

## Definition

Solve the problem with the smallest clear change while preserving the project's core extensibility boundaries.

## Rules

- Prefer existing patterns and existing dependencies.
- Keep functions and modules small, readable, and focused.
- Do not introduce heavy generic frameworks (e.g., full custom ECS, plugin registries, DI containers, or speculative engine subsystems) unless required by an approved spec.
- Avoid speculative abstractions for features not yet requested.
- Remove dead or unnecessary code when discovered.
- Stop when acceptance criteria are satisfied.

## Project Invariant (Not Premature Abstraction)

For this turn-based RPG, the following two practices are **core invariants**, never over-engineering:
1. Keeping pure game logic decoupled from `pygame-ce`.
2. Keeping game content (enemies, items, skills, encounters, story/dialogue) in external data files rather than hardcoded engine branches.
