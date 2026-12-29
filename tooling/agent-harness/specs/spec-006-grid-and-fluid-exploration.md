# Spec 006 — Unified Grid, Map Data, Camera, and Fluid Exploration

- **Identifier:** `spec-006`
- **Title:** Unified Grid, Map Data, Camera, and Fluid Exploration
- **Mode:** `full` — New core systems (grid, pathfinding, exploration) and a new data schema (maps) that later combat and dungeon work build on.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-29)

---

## Summary

Add the logical tile grid that the whole game will run on, load maps from JSON, and let the party leader walk them fluidly in a 3/4 top-down view with a following camera. The result is a playable test map. Existing tavern, journey, and combat flows keep working unchanged.

---

## Outcome

- From the tavern screen, the player opens a test map and sees only the party leader on it, with the party portraits on screen.
- The leader moves in 8 directions by holding keys or clicking a destination, with no pause between tiles.
- Walls, obstacles, and height differences are respected, and the camera follows.
- The player talks to a patrolling NPC, steps on a trigger, reads a short message, and returns to the tavern.
- A new map can be added by writing a JSON file, with no code change.

---

## Acceptance Criteria

### Grid and movement rules (pure Python)
1. A tile exposes `is_walkable`, `movement_cost`, `blocks_vision`, `cover`, `elevation`, `occupant`, and `ground_effects`. Fields not used until combat are stored and loaded but have no behavior yet.
2. Movement uses 8 directions with Chebyshev distance.
3. A diagonal step is rejected if either of the two orthogonal tiles beside it cannot be crossed (no corner cutting).
4. A tile holds at most one entity.
5. A step between tiles that differ by one level is allowed. A larger difference is allowed only if one of the two tiles is stairs. Climbing adds `1` movement cost per level.
6. A* returns the cheapest route (counting `movement_cost` and climbing), or an empty result when none exists. Results are deterministic.

### Exploration state (pure Python)
7. Each leader step advances the world tick by `1`; patrolling NPCs advance along their waypoints on that tick and wait when their next tile is occupied.
8. Entering a trigger tile, or interacting with an adjacent NPC, returns a structured request (in this spec, only `message`). One-shot triggers fire once.

### Map data
9. Maps live in `data/maps/<map_id>.json` with: a character grid, a legend, an elevation grid of the same size, a spawn point, NPCs, and triggers.
10. Loading rejects, with a clear error: uneven rows, mismatched grid sizes, unknown legend symbols, and out-of-bounds or non-walkable spawn, NPC, waypoint, or trigger positions, and overlapping entities.

### Presentation
11. The world is drawn with 32×32 tiles at 2× scale; characters are 32×48 and anchored at the feet. Text and portraits are drawn at window resolution (1280×720).
12. Render layers exist in this order: ground, ground decals, tactical UI, entities and props (Y-sorted), VFX, lighting and fog. The last two stay empty.
13. A step updates the logical position immediately and tweens the sprite in `0.15–0.2 s`. A held key or remaining path continues without a pause.
14. Controls: arrows or WASD (two keys for diagonals), left click to move, `E` or `Space` to interact, `Escape` to close a message or leave the map. Clicking an NPC walks next to it and interacts. Any key press cancels a click route.
15. The camera follows the leader, stops at map edges, and centers maps smaller than the screen.
16. Character sheets load from `assets/characters/<sprite_id>.png` (rows: facing direction; columns: walk frames), with a drawn placeholder when the file is missing.
17. Party portraits (72×72, with HP) are shown in a corner.

### Regression
18. All existing tests pass, no `pygame` import appears in `core/` or `data_loader/`, and the current tavern, journey, and combat flows behave as before.

---

## Proposed Plan

| Area | Files |
| --- | --- |
| Grid and tiles | new `core/grid.py` |
| A* and step rules | new `core/pathfinding.py` |
| Leader, NPCs, world tick, triggers | new `core/exploration.py` |
| Map loading and validation | new `data_loader/map_loader.py`, `data/maps/test_grounds.json` |
| Map scene, camera, layers, input | new `ui/exploration_scene.py`, `ui/camera.py`, `ui/character_sprites.py` |
| Entry and exit | `ui/app.py`, `ui/tavern_scene.py` (temporary **Explore Test Map** button) |

Task order:
1. Grid, step rules, and pathfinding.
2. Map schema, loader, and test map (about 40×24, so the camera scrolls; includes walls, difficult terrain, two height levels, and stairs).
3. Exploration state: movement, occupancy, patrols, triggers.
4. Scene, camera, rendering layers, tweening, input, and portraits.

The map loader is the only module that knows the file format, so LDtk can replace it later.

**Verification:** `pytest` (test-first) for tasks 1–3; headless smoke tests for the scene; manual playtest checklist for movement feel, camera, and readability.

---

## Data & Extensibility Impact

Illustrative map shape (final field names are set during implementation):

```json
{
  "id": "test_grounds",
  "legend": { "#": "wall", ".": "floor", "~": "mud", "S": "stairs" },
  "tiles":     ["#####", "#..S#", "#####"],
  "elevation": ["00000", "00120", "00000"],
  "spawn": [1, 1],
  "npcs": [],
  "triggers": []
}
```

---

## Assumptions

- Sprites face 4 directions; diagonal movement uses the horizontal facing.
- The world tick only drives patrols for now, since no out-of-combat statuses or regeneration exist yet.
- The portraits show whatever party the campaign currently has.
- The test map is a development area and is removed or replaced when real maps arrive.

---

## Constraints

- Python 3.11+, `pygame-ce`, `pytest`; no new dependencies.
- Grid, pathfinding, exploration, and loading have no `pygame` imports.
- English-only repository content.
- Work happens on the branch `feat/grid-exploration`.

---

## Non-Goals

- Combat on the grid, line of sight, fog of war, cover effects, falling damage, ground effects.
- Enemies on the map.
- Portrait-and-textbox dialogue, the walkable tavern, the fixed four-class party, hidden classes, and moving the journey onto maps (planned as `spec-007`, world integration).
- Final art, lighting, audio, LDtk, save/load.
