# Fenrigaard

A 2D turn-based RPG prototype inspired by D&D 5e, built with Python and `pygame-ce`. Create a hero, recruit a party at the tavern, and follow a branching journey with skill checks and combat.

## Requirements

- Python 3.11 or newer
- Windows PowerShell (commands below)

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Run

```powershell
python -m fenrigaard
```

## Test

```powershell
python -m pytest
```

## Project Layout

| Path | Contents |
| --- | --- |
| `src/fenrigaard/core/` | Game rules in pure Python (no `pygame` imports) |
| `src/fenrigaard/data_loader/` | JSON loading and validation |
| `src/fenrigaard/ui/` | `pygame-ce` scenes and procedural art |
| `data/` | Classes, races, companions, actions, enemies, encounters, and events |
| `tests/` | `pytest` suite |
| `.agent-harness/`, `tooling/agent-harness/` | Spec-driven development workflow and its artifacts |
