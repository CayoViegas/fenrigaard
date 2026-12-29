# Task 008 — Grid, Step Rules, and Pathfinding

- **Identifier:** `task-008`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

Spec criteria: 1-6.

## Scope
- `src/fenrigaard/core/grid.py`: `Position = tuple[int, int]`; `Cover` enum (`NONE`, `HALF`, `FULL`); `Tile` with `is_walkable`, `movement_cost` (>= 1), `blocks_vision`, `cover`, `elevation`, `is_stairs`, `occupant: str | None`, `ground_effects`; `GridMap` with bounds checks, tile access, and place/move/remove of occupants (one entity per tile).
- `src/fenrigaard/core/pathfinding.py`: `chebyshev(a, b)`; `step_cost(grid, a, b) -> int | None` for adjacent tiles; `find_path(grid, start, goal) -> list[Position]` (excludes `start`; empty when unreachable or `start == goal`; occupied tiles are impassable).

## Rules
- 8 directions. A step costs the destination `movement_cost` plus `1` per level climbed.
- A difference of more than one level is illegal unless one of the two tiles is stairs.
- A diagonal is illegal unless, for both orthogonal neighbors, the terrain steps origin -> neighbor and neighbor -> destination are legal. Occupants do not block corners.
- A* is deterministic.

## Out of Scope
Map files, exploration state, UI.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- All repository content is in English.

## Verification Log
- Delivered: `src/fenrigaard/core/grid.py`, `src/fenrigaard/core/pathfinding.py`, `tests/test_grid.py`, `tests/test_pathfinding.py`.
- Red: `python -m pytest tests/test_grid.py tests/test_pathfinding.py` failed at collection (modules missing) before implementation.
- Automated (`pytest`): the two new files, 46 passed; full suite, 171 passed. A private helper was renamed afterwards and the full suite re-run.
- Purity: no `pygame` import in `core/` or `data_loader/` (text search; the only matches are docstrings).
- Headless smoke / playtest: not applicable (pure logic).

### Implementation notes
- `step_cost` checks terrain only; occupancy is rejected by `find_path` and `GridMap.place`/`move`. Task-010 must check occupancy before stepping.
- `GridMap.move` does not validate step legality.
- Equally cheap routes are broken by fewest diagonal steps, then fixed direction order.
- The corner rule checks both legs through each side tile, so diagonal legality is symmetric between walkable tiles.

### QA rework (Finding 1)
- Red: three new tests in `tests/test_pathfinding.py` failed before the fix (the two QA layouts in both directions, and symmetry over every 2x2 layout with elevation 0-3 and any stairs).
- Automated (`pytest`): after the fix, full suite, 174 passed.
