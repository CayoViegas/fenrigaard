# Fenrigaard

A 2D turn-based RPG prototype inspired by D&D 5e, built with Python and `pygame-ce`. Create a hero, lead a party of four out of a walkable tavern, and follow a branching journey on foot with portrait dialogue, skill checks, and turn-based tactical combat fought on the same map.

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

## Controls

| Keys | Action |
| --- | --- |
| WASD / arrows, or click | Walk |
| E / Space, or click an NPC | Talk |
| C | Party sheet |
| Esc | Close what is open, or pause menu |

### In combat

| Input | Action |
| --- | --- |
| Click a blue tile | Move (the path shows its cost; a red `!` marks an opportunity attack) |
| 1-9, or the action bar | Pick an action, Dash, Disengage, or Revive |
| Click a marked creature | Use the picked action on it |
| Space | Confirm a die, or end the turn |
| Right-click / Esc | Cancel the selection (Esc opens the pause menu when nothing is selected) |
| WASD / arrows | Look around |
| Mouse wheel | Scroll the combat log |

Ranged attacks have range, need line of sight, lose against half cover and with an enemy adjacent, and gain or lose from high and low ground. A hero at 0 HP can be revived by an adjacent ally; if all four fall, it is Game Over.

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
| `data/` | Classes, races, companions, actions, enemies, encounters, events, terrains, and maps |
| `tests/` | `pytest` suite |
| `.agent-harness/`, `tooling/agent-harness/` | Spec-driven development workflow and its artifacts |
