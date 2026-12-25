# Task 003 — Playable `pygame-ce` Combat Arena & Asset-Ready Placeholder Layer

- **Identifier:** `task-003`
- **Parent Spec:** `tooling/agent-harness/specs/spec-001-core-foundation-and-dice-combat.md`
- **Depends On:** `task-002`
- **Status:** `Complete`
- **Verification Type:** Pygame Presentation (Headless Smoke Test + Manual Playtest Checklist)

## Scope

1. Implement `src/dnd2d/ui/__init__.py` and `src/dnd2d/ui/assets.py`:
   - `AssetProvider`: resolves `sprite_id: str` into a cached `pygame.Surface` of requested size.
   - Checks an optional `assets/sprites/<sprite_id>.png` path first (using `pathlib.Path`), loading and scaling real artwork if present.
   - Falls back cleanly to crisp, visually distinct `pygame-ce` geometric placeholder shapes + initials/emblem per `sprite_id` (differentiating fighter, wizard, rogue, cleric, goblin, skeleton, orc, bandit, giant_rat, and unknown future IDs deterministically).
2. Implement `src/dnd2d/ui/combat_scene.py`:
   - Thin `pygame-ce` presentation scene backed entirely by `dnd2d.core.combat` and `dnd2d.data_loader.loader`.
   - Displays:
     - Top initiative/turn order bar highlighting the active combatant.
     - Party cards on the left and randomized enemy cards on the right (sprite from `AssetProvider`, name, HP bar + numbers, AC badge, defending indicator, defeated visual state).
     - Bottom-left action panel for the active player character (clickable action buttons + number keys `1`-`9` and clear target selection by clicking a target card or pressing `Enter`/`Space` for self/default target).
     - Bottom-right live dice & combat log showing recent rolls, modifiers, crits, and outcomes.
     - Smooth enemy turn pacing using clamped `dt` (e.g., ~0.45s delay before each enemy acts so the player can read every enemy roll).
     - Victory / Defeat banner with a clickable **New Random Fight** button (and `R` shortcut) that rolls a fresh randomized encounter from `encounters.json`.
3. Implement `src/dnd2d/ui/app.py` and `src/dnd2d/main.py` (`src/dnd2d/__main__.py` so `python -m dnd2d` works seamlessly):
   - Clean `pygame-ce` main loop with clamped `dt`, graceful `QUIT` / `Escape` handling, and data directory resolution via `pathlib.Path`.
4. Add headless smoke test `tests/test_smoke_ui.py`:
   - Runs with `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy` (set before `pygame.init()`).
   - Verifies `AssetProvider` produces valid surfaces for every `sprite_id` in `data/classes.json` and `data/enemies.json`.
   - Verifies `CombatScene` initializes, handles a player action + target click/execution, ticks through enemy turns via `update(dt)`, renders onto a display surface without error, and supports restarting a new fight.
   - Do **not** mock `pygame.Surface` or `pygame.draw`.
5. Record a clear manual **Playtest Checklist** in the Verification Log.

## Acceptance Criteria

- `python -m pytest` passes all tests including `tests/test_smoke_ui.py`.
- `python -m dnd2d` launches cleanly (verified via headless smoke + Playtest Checklist for live window).
- Core engine and data loader remain 100% free of `pygame` imports.

## Verification Log

### Automated (`pytest`)
- Command: `python -m pytest -v`
- Result: **85 passed in 0.99s** (80 existing pure-logic/data-loader tests + 5 new headless UI smoke & architecture tests in `tests/test_smoke_ui.py`).
- Confirmed zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/` via AST verification in `tests/test_smoke_ui.py::test_core_and_data_loader_have_zero_pygame_imports`.

### Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`)
- Executed via `tests/test_smoke_ui.py` (without mocking `pygame.Surface` or `pygame.draw`):
  - `AssetProvider` generates, caches, and returns exact-size `pygame.Surface` instances for every `sprite_id` in `data/classes.json` and `data/enemies.json`, unknown future `sprite_id`s, and real PNG files saved to `assets/sprites/<sprite_id>.png`.
  - `CombatScene` initializes from real `data/*.json`, renders to a 1280x720 display surface, accepts keyboard (`1`–`9`, `Enter`, `R`) and mouse click inputs (action selection, target card click, restart button click), steps enemy turns with clamped `dt`, reaches `VICTORY`/`DEFEAT`, and restarts a fresh randomized encounter.
  - `GameApp` runs a multi-frame loop headlessly (`max_frames=3`) and exits cleanly.
- Verified module entry point headlessly with `PYTHONPATH=src`:
  - `$env:PYTHONPATH="src"; $env:SDL_VIDEODRIVER="dummy"; $env:SDL_AUDIODRIVER="dummy"; python -c "import dnd2d.__main__; from dnd2d.ui.app import GameApp; GameApp().run(max_frames=2); print('OK')"` -> `OK` (exit code 0).

### User Playtest Needed — Playtest Checklist
Visual layout, colors, text readability, hover feedback, and combat pacing require live window verification on Windows:

1. **Launch command (Windows PowerShell from project root):**
   - Without editable install: `$env:PYTHONPATH="src"; python -m dnd2d`
   - Or after `pip install -e .`: `python -m dnd2d`
2. **Visual & HUD checks:**
   - Confirm a 1280x720 window titled `D&D 2D — Combat Arena` opens cleanly.
   - Confirm the top initiative bar displays `Round 1` and ordered turn chips with the active combatant highlighted in gold.
   - Confirm 4 party cards appear on the left (`Aldric`, `Lyra`, `Pip`, `Bram`) and 2–4 randomized enemies appear on the right, each with a distinct geometric placeholder sprite, HP bar + numbers, and AC badge.
3. **Controls & combat flow checks:**
   - Select actions using both mouse clicks on the bottom-left action buttons and number keys `1`–`3`.
   - Confirm valid target cards highlight in cyan when an action is selected.
   - Execute an attack by clicking a highlighted enemy card, and another by pressing `Enter` or `Space`.
   - Use a defensive action (e.g., `Arcane Ward` on Lyra or `Evade` on Pip) and confirm the `DEFENDING` badge and boosted `AC X (+3)` appear until that hero's next turn.
   - Use a heal action (e.g., `Second Wind` or `Cure Wounds`) and confirm HP updates and green feedback flashes.
   - Observe enemy turns: confirm each enemy pauses briefly (~0.45s) before acting so every enemy dice roll is readable in the bottom-right **Dice & Combat Log**.
   - Confirm defeated combatants appear dimmed with a `DEFEATED` badge.
4. **End-of-combat & restart checks:**
   - Play an encounter through to `VICTORY!` or `DEFEAT` and confirm the centered banner appears without hiding the combat log.
   - Click **New Random Fight [R]** (and also test pressing `R`) to confirm a new randomized enemy group spawns and combat resets cleanly.
   - Press `Esc` or click the window close button (`X`) to confirm the app exits cleanly.
