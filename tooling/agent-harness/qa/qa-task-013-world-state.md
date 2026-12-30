# QA Review — Task 013: World State, Exits, Event Requests, Persistence

- **Task:** `tooling/agent-harness/tasks/task-013-world-state.md`
- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md` (criteria 6-10)
- **Date:** 2026-12-30
- **Verdict:** **Pass** (non-blocking findings below)

## Automated Verification (independent)
- `python -m pytest -q`: 316 passed.
- No `pygame` import in `core/` or `data_loader/`.
- Throwaway probes (outside the repository): re-entering a message + event trigger; arrival tile held by a patrol; hidden NPC removal across travel; journey reset and map template purity.

## Acceptance Criteria
| Item | Result |
| --- | --- |
| Exits with flag/event locks and locked message (6) | Met |
| NPC and trigger events at a node; resolved events do not restart (7) | Met |
| Locks support an enforced journey order (8, mechanism only; maps are task-014) | Met |
| Positions, patrols, fired triggers, resolved events persist across maps (9) | Met |
| `hide_after_event` NPCs removed and tiles freed, visited and unvisited maps (10) | Met |
| Cross-file validation in `load_maps` | Met |
| `EventSession`: surrender, victory, defeat | Met; parity with `JourneyState.resolve_combat_return` |
| `reset_journey` | Met; maps and events restored, templates untouched, flags and HP not owned by `WorldState` |
| Data-driven, logic separate from presentation | Met |

After a surrender or victory the event stays unresolved until the session completes. After a defeat the pending nodes are dropped and the event stays unresolved, which suits Game Over.

## Findings (non-blocking)
1. **Low: `once` is ignored for the message of a trigger that also has an event.** With `once: true`, `message`, and `event`, the message is shown on every entry until the event is resolved (confirmed by probe). The `TriggerDef` docstring ("`once` limits the message") and the Verification Log ("`once` limits only trigger messages") say otherwise. No shipped data uses both. Before task-014 authors such a trigger, either record the trigger in `fired_triggers` for the message or correct the wording, and add a re-entry test.
2. **Low: a displaced or direct arrival does not run triggers.** If a patrol holds the arrival tile, `ExplorationState.enter` can put the leader on a neighboring trigger tile (confirmed by probe), from which it can walk on without firing it. It could also pick an exit tile or a tile beyond the blocker. `load_maps` also accepts an arrival placed on a trigger tile. Task-014 should keep patrols and triggers away from exit arrivals, ideally with a content test.

## Notes for Task-016
- `ui/exploration_scene.py` drops event, service, and exit requests; no shipped map produces them yet.
- After `resolve_event`, `use_exit`, or `reset_journey`, the scene must resync its actors and map state. A pending `_target_npc` for a removed NPC would raise `KeyError`.
- A completed `EventSession` does not mark itself resolved; the caller must call `WorldState.resolve_event`.
- Game Over needs a new campaign and `WorldState`; `reset_journey` is only for replaying after the cavern gate.

## Playtest Checklist
Not required: no visible behavior changed.
