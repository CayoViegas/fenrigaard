# Task 014 — Tavern, Forest, and Cavern Entrance Maps

- **Identifier:** `task-014`
- **Parent Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Status:** `Complete`
- **Verification Type:** Data + content tests (`pytest`)

Spec criteria: 5, 8, 10. Depends on: task-013.

## Scope
- `data/maps/tavern.json`, `forest.json` (crossroads and shrine), `cavern_entrance.json`, using `data/terrains.json` (new terrains allowed, e.g. tree, water, table).
- Innkeeper with the `tavern_rumors` event and `long_rest` service; a training NPC with `training`; the tavern door requires `tavern_rumors`.
- Crossroads and shrine sit on chokepoints that cannot be walked around; the forest exit to the cavern requires both events. Speakers and ambushers leave with `hide_after_event` where the story removes them. The cavern gate starts `cavern_gate`.
- `data/events.json`: adjust only text that depends on recruiting.
- Tests: every map loads, every exit arrival and event is reachable, and no stage can be skipped (check by pathfinding with the chokepoints blocked).

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log
- **Files:** `data/maps/tavern.json` (18x12), `forest.json` (34x17), `cavern_entrance.json` (24x15), `data/terrains.json` (new `tree` and `table`), `tests/test_world_maps.py`. `test_grounds.json` kept.
- **Layout:** the tavern door (south) requires `tavern_rumors`. The forest has two rock ridges with a two-tile gap each, a trigger on every gap tile (crossroads, then shrine); the cavern exit requires both events. The cavern gate is a two-tile tunnel with `cavern_gate` triggers and two raiders that start the same event. Speakers and ambushers use `hide_after_event`. No patrols; no trigger has a `message`; arrivals are at least 3 tiles from triggers.
- **`data/events.json`:** unchanged; no text depends on recruiting.
- **Automated (pytest):** `python -m pytest -q`: 328 passed. `tests/test_world_maps.py` failed before the maps existed (12 failed) and passes now: reachability from every arrival (NPC tiles blocked), stages cannot be skipped with chokepoints blocked, lock order, and a full walk of the journey through `WorldState`.
- **Headless render:** the three maps were rendered at full size with `ExplorationScene` to PNGs outside the repository and inspected.
- **Renderer limits (no renderer change in this task):** tree, table, and pillar all draw as stone columns, rock as brick wall, and ground is green everywhere, including the tavern.
- **Note:** the `depart_immediately` outcome text in `tavern_rumors` says the party steps into the forest, but the player now still has to walk to the door. Not recruiting-related, so left as is.
- **User Playtest Needed** (the maps are reachable in the game only after task-016): the tavern reads as a tavern and fits the screen; the forest and cavern gaps are easy to find; the leader is not badly hidden behind walls in the gaps; the walk between stages does not feel too long.
