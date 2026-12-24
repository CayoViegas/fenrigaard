# Skill: Python Style

## Definition

Write clean, idiomatic modern Python (3.11+) consistent with the repository.

## Rules

- Prefer repository conventions over external style guides; otherwise follow PEP 8.
- Use `dataclasses` and `Enum` for structured game state, grid coordinates, actions, and events.
- Add clear type annotations on public functions, methods, and data models.
- Use `pathlib.Path` for asset and data file paths (Windows-safe; never hardcode POSIX-only separators).
- Prefer simple functions, small classes with clear responsibilities, and explicit control flow.
- Avoid clever metaprogramming or dynamic magic unless clearly justified.
