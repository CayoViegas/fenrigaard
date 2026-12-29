# QA Review — Task 010: Exploration State

- **Task:** `tooling/agent-harness/tasks/task-010-exploration-state.md`
- **Spec:** `spec-006` (criteria 4, 7, 8)
- **Reviewer:** qa-reviewer (independent)
- **Date:** 2026-12-29
- **Verdict:** **Pass**

## Files Reviewed
- `src/fenrigaard/core/exploration.py`
- `tests/test_exploration.py`

## Verification Performed
- **Automated (pytest):** `python -m pytest -q -p no:cacheprovider` -> 244 passed.
- **Import check:** no `pygame` import in `core/` or `data_loader/`.
- **Randomized probe** (temporary script outside the repository, seed 1): 1,866 random maps, 25,439 leader steps, 12,865 NPC moves. No violation of: one entity per tile; grid occupancy matching reported positions; legal NPC steps; tick advancing only on successful steps; `path_next_to` routes being legal, unoccupied, and ending adjacent.
- **Headless smoke / playtest:** not applicable (pure logic).

## Acceptance Criteria
| Item | Result | Evidence |
| --- | --- | --- |
| Criterion 4: one entity per tile | Pass | Occupancy checked before every move; prefixed occupant ids; probe invariant |
| Criterion 7: tick and patrols | Pass | Only successful steps advance the tick; NPCs loop and wait on occupied tiles, including the leader's |
| Criterion 8: structured requests, one-shot triggers | Pass | `MessageRequest` for triggers and adjacent NPCs; once/repeat covered by tests |
| Task scope (`try_step`, `path_to`, `path_next_to`, `interact`) | Pass | All present and tested; no out-of-scope features |
| Architecture | Pass | No `pygame`; content comes from `MapData`; no randomness involved |
| English-only content | Pass | |

## Findings
No blocking defects. Non-blocking notes:

1. **Waypoint reachability** is checked when `ExplorationState` is built, not at load. A map with an unreachable waypoint passes `load_map` and then raises `ValueError`. Criterion 10 does not require the check, but task-011 should handle or surface this error.
2. **Adjacency** is plain Chebyshev 1, so interaction works diagonally across a wall corner or across any height difference. This matches the task wording; revisit if maps expose it.
3. **Patrol order:** NPCs move in map order, so an NPC following another may wait one tick. Two NPCs walking head-on wait indefinitely. Both are consistent with the "wait when occupied" rule; map authors should avoid crossing routes in narrow corridors.
4. **Test gap (minor):** no test makes `path_next_to` choose between neighbor tiles of differing cost (for example mud). The probe checks route legality, not cheapness; the ranking was reviewed by reading it against `find_path`.
