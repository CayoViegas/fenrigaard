# Skill: Dependency Minimization

## Definition

Keep dependencies lean so the prototype stays fast to install, easy to debug, and portable.

## Baseline Stack

The project's baseline stack is:
- Python standard library (`json`, `tomllib`, `dataclasses`, `enum`, `random`, `pathlib`, etc.)
- `pygame-ce` (runtime)
- `pytest` (development/testing)

## Rules

- Prefer the standard library and existing dependencies before adding new packages.
- Do not add heavy libraries for problems easily solved in a few clear lines of Python.
- Justify any new third-party dependency explicitly in the spec before adding it.
- Never mix legacy `pygame` with `pygame-ce`.
