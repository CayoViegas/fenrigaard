# QA Report — Task 003: Playable `pygame-ce` Combat Arena & Asset-Ready Placeholder Layer

- **Task:** `tooling/agent-harness/tasks/task-003-pygame-combat-arena.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-001-core-foundation-and-dice-combat.md`
- **Reviewer Role:** `qa-reviewer`
- **Verdict:** **Pass**

---

## Independent Verification Executed

### Automated (`pytest`)
- Command: `python -m pytest -v`
- Result: **85 passed in 0.88s** (80 core/data-loader tests + 5 headless UI smoke and architecture boundary tests in `tests/test_smoke_ui.py`).

### Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`)
- Command: `$env:PYTHONPATH="src"; $env:SDL_VIDEODRIVER="dummy"; $env:SDL_AUDIODRIVER="dummy"; python -c "import dnd2d.__main__, dnd2d.main; from dnd2d.ui.app import GameApp; GameApp().run(max_frames=2); print('SMOKE_OK')"`
- Result: `pygame-ce 2.5.8 (SDL 2.32.10, Python 3.14.4)` -> `SMOKE_OK` (exit code 0).

### User Playtest Needed
- Live window visuals, typography readability, hover states, and combat feel remain honestly marked as **User Playtest Needed** with a clear Windows PowerShell Playtest Checklist in `task-003-pygame-combat-arena.md`.

---

## Criteria & Architecture Review

| Check | Status | Evidence |
| --- | --- | --- |
| Asset-ready `AssetProvider` (`sprite_id`) | Pass | `src/dnd2d/ui/assets.py` checks `assets/sprites/<sprite_id>.png` via `pathlib.Path`, scales & caches surfaces by `(sprite_id, size)`, covers all 9 starter `sprite_id`s from `data/classes.json` and `data/enemies.json` with distinct geometric shapes/initials, and deterministically styles unknown future IDs via SHA-256. |
| Thin `CombatScene` & pure-logic separation | Pass | `src/dnd2d/ui/combat_scene.py` delegates all combat rules, targeting, initiative, action resolution, and enemy AI to `dnd2d.core.combat`. Zero combat formulas or AI branches are duplicated in the UI. |
| Zero `pygame` imports in `core/` and `data_loader/` | Pass | Verified independently by `pytest` AST test (`tests/test_smoke_ui.py::test_core_and_data_loader_have_zero_pygame_imports`). |
| Clamped `dt` & smooth enemy turn pacing | Pass | Both `GameApp.run()` (`src/dnd2d/ui/app.py`) and `CombatScene.update()` (`src/dnd2d/ui/combat_scene.py`) clamp `dt` to `<= 0.1s`; enemy actions wait `enemy_turn_delay` (default `0.45s`) so rolls are readable. |
| Controls, HUD & restart flow | Pass | Top initiative bar, left party / right enemy cards (HP bar, AC badge, `DEFENDING` / `DEFEATED` badges), bottom-left action panel (`1`-`9` + mouse clicks), target clicks / `Enter` / `Space`, bottom-right wrapped Dice & Combat Log, Victory/Defeat banner with **New Random Fight [R]** button and `R` shortcut, plus `Esc`/`QUIT` clean exit. |
| Entry point `python -m dnd2d` | Pass | `src/dnd2d/main.py` and `src/dnd2d/__main__.py` cleanly invoke `GameApp().run()`. |
| Honest smoke tests (no fake `Surface` mocks) | Pass | `tests/test_smoke_ui.py` uses real `SDL_VIDEODRIVER=dummy` surfaces without mocking `pygame.Surface` or `pygame.draw`, testing placeholder generation, caching, real PNG disk loading, full combat to outcome, restart via button & `R`, and `GameApp` loop. |
| English-only repository rule | Pass | All inspected UI modules, tests, docstrings, comments, and task verification notes are written in English. |

---

## Minor Non-Blocking Notes (Informational)

- `src/dnd2d/ui/combat_scene.py` defines `_BUTTON_DISABLED` (line 49) which is currently unused; harmless and can be used or removed in a later UI pass.
- Defeated card dimming allocates a small per-frame `pygame.Surface(..., pygame.SRCALPHA)` in `_draw_combatant_card`; negligible for 4–8 cards in M1, easy to cache if card counts grow later.

---

## Lifecycle Action

- Updated `tooling/agent-harness/tasks/task-003-pygame-combat-arena.md` status: `QA` -> `Complete`.
