# Task 009 — Map Schema, Loader, and Test Map

- **Identifier:** `task-009`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

Spec criteria: 9-10. Depends on: task-008.

## Scope
- `data/terrains.json`: terrain definitions (`floor`, `wall`, `mud`, `stairs`, `pillar`) with walkable, movement cost, blocks vision, cover, and stairs flags.
- `data/maps/test_grounds.json` (about 40x24): `id`, `name`, `legend` (symbol to terrain id), `tiles` (rows), `elevation` (digit rows), `spawn`, `npcs` (`id`, `name`, `sprite_id`, `position`, `waypoints`, `message`), `triggers` (`id`, `position`, `message`, `once`). Include walls, mud, two or more height levels, stairs, a patrolling NPC, and at least one one-shot trigger. Every NPC, waypoint, and trigger is reachable from spawn.
- Definition dataclasses (`MapData`, `NpcDef`, `TriggerDef`) in `src/fenrigaard/core/maps.py`.
- `src/fenrigaard/data_loader/map_loader.py`: `load_map(data_dir, map_id) -> MapData` returning a fresh `GridMap` on each call. Follow the error conventions of `data_loader/loader.py`. It is the only module that knows the file format.
- Reject with clear errors: uneven rows, mismatched grid sizes, unknown legend symbols or terrain ids, out-of-bounds or non-walkable spawn/NPC/waypoint/trigger positions, overlapping entities, duplicate ids.

## Out of Scope
Exploration behavior, UI.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- All repository content is in English.

## Verification Log
- Delivered: `src/fenrigaard/core/maps.py`, `src/fenrigaard/data_loader/map_loader.py`, `data/terrains.json`, `data/maps/test_grounds.json`, `tests/test_map_loader.py`.
- Red: `python -m pytest tests/test_map_loader.py` failed at collection (`map_loader` missing) before implementation.
- Automated (`pytest`): full suite, 216 passed (re-run after a final message text change in the test map).
- Purity: no `pygame` import in `core/` or `data_loader/` (text search; the only matches are docstrings).
- Headless smoke / playtest: not applicable (pure data and logic). Map layout and readability are to be checked in the task-011 playtest.

### Implementation notes
- The returned grid has no occupants; task-010 places the leader and NPCs.
- `map_loader` reuses the private field helpers of `data_loader/loader.py`.
- All fields are required, including `npcs`, `triggers`, `waypoints` (may be empty lists) and `once`; the map `id` must match the file name.
- Overlap rejection covers spawn and NPC positions, and trigger against trigger; a trigger may share a tile with the spawn or an NPC.
- NPC and trigger ids are unique within their own kind, not across both.
- Reachability of NPCs, waypoints, and triggers is verified by tests on the shipped map; the loader does not enforce it.
