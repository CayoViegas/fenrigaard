# QA — Task 014: Tavern, Forest, and Cavern Entrance Maps

- **Task:** `tooling/agent-harness/tasks/task-014-world-maps.md`
- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md` (criteria 5, 8, 10)
- **Verdict:** **Pass**

## Verification performed
- `python -m pytest -q`: 328 passed.
- No `pygame` import in `core/` or `data_loader/`.
- Independent flood fill over the loaded maps using `step_cost` (terrain, elevation, corner cutting), treating trigger tiles as "may not be entered" instead of turning them into walls:
  - Without the crossroads triggers, the tavern-side arrival `[2, 8]` reaches no further than x=11: no shrine trigger, no cavern exit.
  - Without the shrine triggers, it reaches no further than x=22: no cavern exit.
  - Without the gate triggers, the cavern arrival reaches no further than x=15.
  - With every NPC standing, no walkable tile other than the NPC tiles becomes unreachable on any map, so no NPC blocks a chokepoint.
  - From every reachable tile, every exit of that map can be reached (no one-way pockets).
- Stage order: the tavern door requires `tavern_rumors`; the cavern exit requires both forest events. Event triggers keep firing until the event is resolved.
- Goblins and raiders carry `hide_after_event` matching their event. The innkeeper and training master stay.
- Data: the only terrain additions are `tree` and `table`; `data/events.json` is unchanged and no text mentions recruiting.

## Acceptance criteria
| Item | Result |
| --- | --- |
| Three maps with the scoped NPCs, triggers, exits, and locks | Met |
| Criteria 5, 8, 10 (data side) | Met |
| Content tests (load, reachability, no skipping) | Met |
| Tests pass, no `pygame` in logic, English content | Met |
| Game still runs | Met by the smoke tests; the new maps are not wired into the game until task-016 |

## Findings
No blocking findings.

Follow-ups for task-016 (not defects of this task):
1. `ExplorationScene._apply_step` only stops movement for `MessageRequest`. It must also stop the click route and held keys on `EventRequest` and `ExitRequest`. Otherwise the leader could walk past an event trigger before the dialogue opens. The exit lock would still prevent reaching the cavern.
2. An event must reach `resolve_event` when it finishes, or its triggers and speakers stay active.

Minor, non-blocking:
- Innkeeper Martha at `[5, 2]` stands beside the end of the counter (tables at x=1..4, row 3) rather than behind it. Check this in the playtest.

## Not verified
- The headless renders reported by `task-coder` were not repeated.
- Visual readability and walking distance need the user playtest listed in the task, possible after task-016.
