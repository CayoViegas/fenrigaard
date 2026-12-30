# Task 013 — World State, Exits, Event Requests, Persistence

- **Identifier:** `task-013`
- **Parent Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

Spec criteria: 6-10. Depends on: task-012.

## Scope
- `core/maps.py` and `data_loader/map_loader.py`:
  - `exits`: `id`, `position`, `target_map`, `target_position`, optional `required_flag`, optional `required_events`, `locked_message`.
  - NPC optional fields: `event` (`event_id`, `node_id`), `hide_after_event`, `service` (`long_rest` or `training`).
  - Trigger optional `event`; a trigger needs `message` or `event`.
  - Validation across files: unknown target map, non-walkable or out-of-bounds arrival, unknown event or node, unknown service.
- `core/exploration.py`: typed requests for message, event, and service. An NPC with an unresolved event starts it; once resolved, it offers its service or message. A trigger whose event is resolved does nothing. NPCs with `hide_after_event` resolved are removed and free their tile.
- `core/world.py` (`WorldState`): current map, per-map exploration state kept for the whole campaign (positions, patrols, fired triggers), resolved events, travel through exits (locked exits return the message), and `reset_journey()` so the journey can be played again (party HP and story flags are kept).
- `core/events.py`: an `EventSession` for one running event (current node, pending victory and surrender nodes, resolution of a combat return, completion). Keep `JourneyState` until task-016 removes it.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log
**Automated (pytest), 2026-12-30**
- Baseline before the task: 267 passed.
- Red: the new tests failed at collection (missing `EventRequest`, `EventSession`, `core.world`).
- Green: `python -m pytest -q` -> 316 passed.
- No `pygame` import in `core/` or `data_loader/` (searched).
- New coverage: `tests/test_world.py`; additions to `tests/test_exploration.py`, `tests/test_map_loader.py`, `tests/test_events.py`.

**Headless smoke:** the existing exploration scene tests in `tests/test_smoke_ui.py` (test map) pass.

**User playtest needed:** none for this task; no visible behavior changed.

**Implementation choices (not fixed by the scope)**
- `once` limits only trigger messages; a trigger event fires until its event is resolved. A trigger with both yields a message request and then an event request.
- `locked_message` is required only on exits that have a requirement.
- `required_flag` is a free string (flags have no registry); event ids are validated.
- If a patrol holds the arrival tile, the leader is placed on the nearest free tile.
- `reset_journey()` also returns the leader to the start map spawn and restores removed NPCs.
- Cross-map and event references are validated by `load_maps`, not by `load_map`.
- `ui/exploration_scene.py` was minimally adjusted to queue only message requests; full dispatch belongs to task-016.
