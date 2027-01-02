# Task 018 — Line of Sight, Cover, Elevation, and Reach

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pure logic — `pytest` TDD

Spec criteria: 6, 12, 16-19 (geometry). Depends on: none.

## Scope
- New `core/sight.py`: line of sight (vision-blocking tiles and ground higher than both ends), half cover (cover obstacle in a tile adjacent to the target on the attacker's side, attacker not adjacent), range in Chebyshev tiles, elevation attack modifier (+2/-2), melee reach (at most one level).
- `core/pathfinding.py`: reachable tiles within a movement budget with cost and path, passing through allies, never ending on an occupant or crossing hostiles. Keep exploration behavior unchanged.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### 2026-12-30 — task-coder

**Delivered**
- `src/fenrigaard/core/sight.py`: `has_line_of_sight`, `has_half_cover`, `in_range`, `elevation_modifier`, `melee_reaches`.
- `src/fenrigaard/core/pathfinding.py`: `reachable_tiles(grid, start, budget, can_pass)` returning `{position: Move(cost, path)}`. `find_path` and `step_cost` are unchanged.
- `tests/test_sight.py` (new) and `tests/test_pathfinding.py` (extended).

**Automated (pytest)**
- Red: `python -m pytest tests/test_sight.py tests/test_pathfinding.py -q` failed at collection (missing module and function).
- Green: the same command, 90 passed.
- Full suite: `python -m pytest -q`, 412 passed. Task-017 was being edited concurrently, so this reflects the tree at the time of the run.
- No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke:** covered by the existing UI smoke tests in the full suite. Nothing in the running game calls the new functions yet.

**User playtest needed:** none for this task.

**Geometry choices where the spec leaves room (for QA and task-019)**
- Sight uses a supercover line; through an exact corner it is blocked only if both side tiles block, so it is symmetric. Endpoints never block.
- Cover counts any tile with `cover` other than `none` (walls included) adjacent to the target and within 45 degrees of the direction to the attacker.
- `has_half_cover` does not know the attack type: the caller applies it to ranged attacks only.
- `melee_reaches` also requires line of sight, so a strike cannot pass between two walls that meet at a corner. It ignores the stairs exception used for movement.
- `can_pass(occupant_id)` is the engine's call for allies and for downed creatures.
