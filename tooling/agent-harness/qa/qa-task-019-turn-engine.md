# QA — Task 019 Turn Engine

- **Task:** `tooling/agent-harness/tasks/task-019-turn-engine.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md` (criteria 5, 11-22)
- **Reviewer:** qa-reviewer
- **Date:** 2026-12-30
- **Verdict:** Pass

## Checks run

- `python -m pytest -q`: 475 passed (matches the coder's report).
- No `pygame` import in `core/` or `data_loader/`.
- Headless smoke (`SDL_VIDEODRIVER=dummy`, `GameApp().run(max_frames=5)`): clean.
- Extra probes (scratch script, not committed): defeat by opportunity attack; surrender by
  opportunity attack (goblin stays on its tile at 1 HP); a second reactor does not act once the
  mover is downed; handaxe thrown at an adjacent enemy takes -1; a downed hero who rolled first
  is skipped. All behaved as expected.

## Criteria

| Criterion | Result |
| --- | --- |
| 5 | Met (reuses `start_combat`, `d20 + DEX`). |
| 11-13 | Met: split movement budget, one action, one bonus action, Dash, Disengage, ally pass-through. |
| 14 | Met, read literally (any step out of an adjacent tile), one per creature per round. |
| 15-19 | Met: cost and range from data, sight, half cover, elevation, adjacent penalty; auto-hits unaffected. |
| 20 | Met: rolling is shared through `resolve_action`; existing combat tests still pass. |
| 21 | Met: downed friends stay on the tile, are ignored by enemies, revived or healed. |
| 22 | Not part of this engine. Raising downed heroes and allies, removing companions, and the leader's final tile are in the scope of task-020/022 and must be verified there. |

Defeat with allies standing and the surrender rule (task scope) are met.

## Architecture and minimality

Pure logic, injected RNG, rules driven by action data. No hardcoded content. The distance-free
API keeps its behavior. No unrelated churn in `combat.py` or `models.py`.

## Non-blocking observations

- Untested: opportunity attack ending the fight (defeat or surrender), expiry of a defensive AC
  bonus in `end_turn`, and Disengage not carrying over to the next turn.
- Interpretations to keep in mind: both sides may pass through a downed friend; a hostile that
  does not fight (a coward) still counts for the -1 adjacent penalty; "adjacent" excludes a
  two-level height difference or a blocked corner.
- For task-021: `reachable` picks the cheapest route regardless of opportunity attacks, so the
  path preview should make provoking steps visible.
- For task-020: `update_outcome` does not look at `Battle.gone`. This is fine while only allies
  flee; a fleeing enemy would leave the fight ongoing.
