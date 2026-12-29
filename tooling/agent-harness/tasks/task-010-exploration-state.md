# Task 010 — Exploration State: Movement, Patrols, Triggers

- **Identifier:** `task-010`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

Spec criteria: 4, 7, 8. Depends on: task-009.

## Scope
- `src/fenrigaard/core/exploration.py`: `ExplorationState` built from `MapData`, holding the leader position, NPC positions, `tick`, and fired one-shot triggers.
  - `try_step(target)` for one adjacent tile, using `step_cost`; reports whether it moved, NPC moves made on that tick, and any requests.
  - `path_to(goal)` and `path_next_to(npc_id)`.
  - `interact(npc_id=None)` returns a message request for an adjacent (Chebyshev 1) NPC, or `None`.
  - `MessageRequest` (speaker, text, source id) is the only request type.
- Only a successful leader step advances `tick` by 1. NPCs then advance one legal step toward their next waypoint (looping), waiting when the next tile is occupied. NPCs never move onto the leader.

## Out of Scope
UI, combat, events, status effects.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- All repository content is in English.

## Verification Log
**Automated (pytest)**, Python 3.14.4, Windows:
- Red: `python -m pytest -q tests/test_exploration.py` failed at collection (`fenrigaard.core.exploration` did not exist).
- First green run: 243 passed, 1 failed. The detour test expected 2 ticks; no corner cutting makes it 4. The test expectation was corrected, not the code.
- Final: `python -m pytest -q` -> 244 passed.
- `pygame` import check in `core/` and `data_loader/`: none (only docstring mentions).

**Headless Smoke / User Playtest:** not applicable (pure logic); presentation belongs to task-011.

**Files:** `src/fenrigaard/core/exploration.py`, `tests/test_exploration.py`.

**Notes for QA and task-011:**
- `ExplorationState` takes ownership of `MapData.grid`; load the map again for a new visit.
- Occupant ids are `leader` and `npc:<id>`, so authored NPC ids cannot collide.
- Patrol routes are planned on the empty grid, so NPCs wait instead of detouring. A waypoint with no route raises `ValueError` (the loader does not check reachability).
- Terrain legality and occupancy are both checked before every `GridMap.move`.
- A trigger on the spawn tile fires only when entered again. Trigger requests have `speaker=None`.
- `path_next_to` returns an empty list both when already adjacent and when unreachable: call `interact(npc_id)` first.
- Adjacency is plain Chebyshev 1, as specified, so it ignores walls at corners and height differences.
- A click route can be blocked by a patrol: on `moved=False`, recompute or drop the route.
