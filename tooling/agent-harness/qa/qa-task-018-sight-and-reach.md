# QA — Task 018: Line of Sight, Cover, Elevation, and Reach

- **Task:** `tooling/agent-harness/tasks/task-018-sight-and-reach.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Reviewer:** qa-reviewer (independent)
- **Date:** 2026-12-30
- **Verdict:** Pass

## Scope Reviewed
`src/fenrigaard/core/sight.py` (new), `src/fenrigaard/core/pathfinding.py`, `tests/test_sight.py`, `tests/test_pathfinding.py`. Concurrent task-017 changes were ignored.

## Acceptance Criteria (geometry only)

| Spec criterion | Result |
| --- | --- |
| 6 (range and placement geometry) | No bystander logic is in this task's scope; reachability and range primitives are available. |
| 12 (movement) | Met: diagonal 1, difficult 2, climb +1, no corner cutting, pass through permitted occupants, never end on an occupant. |
| 16 (range and sight) | Met: Chebyshev range; vision-blocking tiles and ground higher than both ends block sight. |
| 17 (half cover) | Met: cover obstacle beside the target within 45 degrees of the attacker; none for an adjacent attacker. |
| 18 (elevation and melee) | Met: +2 / -2; melee limited to one level. |
| 19 (adjacent hostile penalty) | Attack-rule work, not geometry delivered here; belongs to the turn engine. |

- Exploration behavior: `find_path` and `step_cost` are unchanged in the diff.
- No `pygame` import in `core/` or `data_loader/`.
- Repository content is in English; no unrelated churn or speculative code.

## Independent Verification
- `python -m pytest -q`: 412 passed (tree including the concurrent task-017 changes).
- Throwaway oracle checks (not committed):
  - Supercover traversal against exact rational segment/tile intersection for every pair on an 8x8 grid: 0 mismatches.
  - `reachable_tiles` against a brute-force relaxation on 1500 random 5x5 grids (cost, diagonal count, path validity, allies and hostiles): 0 mismatches.
  - Sight symmetry with random elevation and blockers on the same grids: 0 asymmetries.
- Running game: covered only by the existing headless UI smoke tests; no game code calls the new functions yet. No playtest is needed for this task.

## Findings
No blocking findings.

## Notes for Later Tasks (non-blocking)
- `has_half_cover` ignores the attack type; task-019 must apply it to ranged attacks only.
- Walls (`cover: full`) beside a visible target grant half cover. This is a reasonable reading of "an obstacle beside it"; full cover in the "cannot be targeted" sense comes from line of sight.
- `melee_reaches` also requires line of sight, so it is false across a corner closed on both sides. Task-019 should use the same function for opportunity attacks so both rules agree.
- `can_pass` must be decided by the engine for downed creatures.
