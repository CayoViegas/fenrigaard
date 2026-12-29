# Task 011 — Exploration Scene, Camera, Sprites, and Controls

- **Identifier:** `task-011`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Status:** `Complete`
- **Verification Type:** Presentation (headless smoke + Playtest Checklist); camera math is `pytest`

Spec criteria: 11-18. Depends on: task-010.

## Scope
- `src/fenrigaard/ui/camera.py`: follow a pixel target, clamp to map edges, center maps smaller than the view.
- `src/fenrigaard/ui/character_sprites.py`: cached sheets from `assets/characters/<sprite_id>.png` (32x48 frames; rows down, left, right, up; 4 columns), with a drawn placeholder that shows facing and walk frame. Diagonals face left or right.
- `src/fenrigaard/ui/exploration_scene.py`: 32x32 world surface scaled 2x; text and portraits at window resolution. Layers in order: ground, ground decals, tactical UI (route preview), entities and props (Y-sorted by base), VFX, lighting and fog (both empty). Height differences must be readable.
- Logical position updates when a step starts; the sprite tweens in 0.15-0.2 s; a held key or remaining route continues with no pause.
- Arrows/WASD (two keys for diagonals), left click to move, click an NPC to walk next to it and interact, `E`/`Space` to interact, `Escape` closes a message or leaves the map, any key press cancels a click route.
- Party portraits 72x72 with HP in a corner, using the campaign's current party.
- `ui/app.py` and `ui/tavern_scene.py`: temporary **Explore Test Map** button, window caption `Fenrigaard — Test Grounds`, and return to the tavern. `app.py` currently quits on `Escape` for every scene: let this scene consume it, leaving other scenes unchanged.
- Smoke tests in `tests/test_smoke_ui.py`.

## Out of Scope
Combat, dialogue portraits, final art.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- All repository content is in English.

## Verification Log
**Automated (pytest)**, Python 3.14.4, pygame-ce 2.5.8, Windows:
- Red: `python -m pytest -q tests/test_camera.py` failed at collection (`fenrigaard.ui.camera` did not exist).
- Final: `python -m pytest -q` -> 257 passed. This includes the camera tests, the existing "no pygame in `core/` or `data_loader/`" test, and new scene smoke tests in `tests/test_smoke_ui.py` (held keys, diagonals, tap, click route and cancel, trigger message, NPC click, layer order, sheet loading, entry and return, broken map, `Escape` handling).
- The scene tests were written after the scene (presentation code, not test-first).

**Headless Smoke:**
- `GameApp().run(max_frames=5)` with dummy drivers: no errors.
- Frames rendered to a temporary folder outside the repository and inspected: tavern button, spawn, mud with route preview, stairs, plateau cliff, low platform, doorway message. Height levels, mud, walls, pillars, and stairs are distinct.

**User Playtest Needed:** movement feel, tween smoothness, camera motion, and readability on a real display.

**Files:** new `src/fenrigaard/ui/camera.py`, `ui/character_sprites.py`, `ui/exploration_scene.py`, `tests/test_camera.py`; changed `ui/app.py`, `ui/tavern_scene.py`, `tests/test_smoke_ui.py`.

**Implementation choices for QA:**
- `E`, `Space`, and left click also close a message, besides `Escape`.
- A trigger message appears when the step that caused it finishes; held keys must be pressed again after a message.
- From standstill, the first key step waits 40 ms so two keys pressed together give a diagonal. A shorter tap still steps once.
- A held direction key takes precedence over a click route.
- Unfired triggers have a small gold diamond marker (development aid).
- Ground type is derived from tile attributes, since the loaded grid keeps no terrain id (cost above 1 is drawn as mud).
- The **Explore Test Map** button is in the tavern top bar and needs no full party.
- Following a patrolling NPC by click may take until it turns a corner or is blocked, because both move one tile per tick.

### Playtest Checklist

PowerShell, from the project root: `$env:PYTHONPATH="src"; python -m fenrigaard`

1. Create a character. In the tavern, click **Explore Test Map**: the caption is `Fenrigaard — Test Grounds`, only the leader is on the map with the two NPCs, and the party portraits with HP are top-left.
2. Hold `D` or an arrow: walking is continuous, with no hitch between tiles. Tap once: exactly one tile.
3. Hold two keys (`W`+`D`): the leader moves diagonally and faces sideways. Diagonals do not cut wall corners.
4. Left click a distant tile: a route preview appears and is followed. Press any key mid-route: it stops.
5. Walk toward the map edges: the camera follows smoothly and stops at the edges.
6. Walk through the doorway: a message appears on arrival; close it. The same trigger does not fire again.
7. Cross the mud (center-south). Check that it reads as difficult terrain and that click routes prefer going around when cheaper.
8. Go up the stairs to the plateau (north-east) and try to climb the cliff directly: only the stairs work. Check that the two heights are obvious. Step onto the low platform (south-west).
9. Click the patrolling guard: the leader walks up and talks. Talk to the lookout with `E` or `Space` while adjacent.
10. Walk behind a wall or pillar: sorting looks right (things further south cover the leader).
11. `Escape` closes a message; with none open it returns to the tavern. Re-enter: the map is reset. `Escape` in the tavern still quits.
12. Back in the tavern, run a journey or quick skirmish: behavior is unchanged.
