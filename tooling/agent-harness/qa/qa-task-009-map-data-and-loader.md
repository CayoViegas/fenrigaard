# QA Review: Task 009 — Map Schema, Loader, and Test Map

- **Task:** `tooling/agent-harness/tasks/task-009-map-data-and-loader.md`
- **Parent Spec:** `spec-006` (criteria 9-10)
- **Verdict:** Pass

## Reviewed Files
- `src/fenrigaard/core/maps.py`
- `src/fenrigaard/data_loader/map_loader.py`
- `data/terrains.json`
- `data/maps/test_grounds.json`
- `tests/test_map_loader.py`

## Independent Verification
- **Automated (`pytest`):** full suite, 216 passed; `tests/test_map_loader.py`, 42 passed.
- **Purity:** no `pygame` import statement in `core/` or `data_loader/`.
- **Mutation probe (temporary script, outside the repository):** 1961 single-value replacements and deletions across the shipped map and terrain files. Every rejected case raised `ValueError`; no other exception type escaped. Every accepted case was a still-valid change (free-form strings, booleans, removed or emptied optional content).
- **Map connectivity:** all 808 walkable tiles are reachable from spawn under the step rules. All triggers remain reachable with NPCs placed on their starting tiles.
- **Headless smoke / playtest:** not applicable. Layout and readability are **not verified**; they belong to the task-011 playtest.

## Acceptance Criteria
| Requirement | Result |
| --- | --- |
| Terrain definitions with all listed flags | Met |
| Test map 40x24 with walls, mud, height levels 0-2, stairs, patrolling NPC, one-shot triggers | Met |
| `MapData`, `NpcDef`, `TriggerDef` in `core/maps.py` | Met |
| `load_map` returns a fresh grid on each call | Met |
| Rejects every listed invalid case with a clear error (spec criterion 10) | Met |
| Loader is the only module that knows the file format | Met |
| New maps need only a JSON file (spec criterion 9) | Met |
| English-only content | Met |

## Findings
No blocking findings.

Non-blocking observations:
1. `map_loader.py` imports the private helpers `_read_json_list`, `_require_int`, and `_require_str` from `loader.py`. This avoids duplication; a shared public module would be cleaner if a third loader appears.
2. A trigger may share a tile with the spawn or an NPC. This is documented in the implementation notes. Task-010 should note that a trigger on the spawn tile fires only when the leader steps onto it again.
3. The loader does not enforce reachability of NPCs, waypoints, or triggers. The task does not require it; tests cover only the shipped map, so later maps can contain unreachable content without a load error.
