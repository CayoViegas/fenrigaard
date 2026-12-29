# QA Review — Task 008: Grid, Step Rules, and Pathfinding

- **Task:** `tooling/agent-harness/tasks/task-008-grid-and-pathfinding.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md` (criteria 1-6)
- **Reviewer:** `qa-reviewer`
- **Date:** 2026-12-29
- **Verdict:** **Pass** (second review; the first review failed on Finding 1)

## Criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 1. Tile fields | Pass | All fields exist in `core/grid.py`; defaults tested |
| 2. 8 directions, Chebyshev | Pass | Unit tests |
| 3. No corner cutting | Pass | Both legs through each side tile are checked; tests and probe |
| 4. One entity per tile | Pass | `GridMap.place`/`move` reject occupied tiles; tested |
| 5. Elevation and stairs | Pass | Unit tests and probe |
| 6. Cheapest, deterministic A* | Pass | 3000 random grids matched an exhaustive Dijkstra on (cost, diagonal count): 0 mismatches |
| Purity, English | Pass | No `pygame` import in `core/` or `data_loader/` |

## Finding 1 (resolved)

First review: `step_cost` checked only `origin -> side` for a diagonal, so a diagonal could be legal in one direction only and pass beside a side tile that could not continue to the destination.

Fix verified: `step_cost` now requires `origin -> side` and `side -> destination` for both side tiles. The independent probe over all 4096 2x2 layouts (elevation 0-3, any stairs) gives 0 one-way diagonals and 0 diagonals allowed past a side tile that cannot continue (previously 792 and 396). Both reproduction layouts are now rejected in both directions. Regression tests for them and for symmetry were added, and the task rule was updated.

## Checks run
- `python -m pytest`: 174 passed.
- Text search for `pygame` imports in `core/` and `data_loader/`: none.
- Temporary probes outside the repository (symmetry enumeration, A* versus Dijkstra).
- Headless smoke and playtest: not applicable (pure logic).

## Observations (non-blocking)
- Scope is minimal; no out-of-scope files were added for this task.
- `step_cost` ignores occupancy and `GridMap.move` does not check step legality, as the task notes; task-010 must handle both.
