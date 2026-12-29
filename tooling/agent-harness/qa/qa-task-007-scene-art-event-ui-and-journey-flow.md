# QA Report — Task 007: Atmospheric Procedural Scene Art, `EventScene` UI, Surrender Feedback & Journey Flow

- **Task:** `tooling/agent-harness/tasks/task-007-scene-art-event-ui-and-journey-flow.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Reviewer Role:** `qa-reviewer`
- **Verdict:** **Pass**

---

## Independent Verification Summary

- **Automated (`pytest`):** Executed `python -m pytest -v` independently on Windows (Python 3.14.4, `pytest 9.2.0`): **125 passed in 2.03s** (0 failed, 0 skipped).
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`):** All 10 tests in `tests/test_smoke_ui.py` passed against a real dummy SDL display with zero mocked `pygame.Surface` or `pygame.draw` calls, including `SceneArtProvider`, `EventScene` (roller selection, skill checks, BG3 dice showcase, combat trigger, surrender routing, and journey completion), `GameApp` routing, and `GameApp.run(max_frames=3)`.
- **User Playtest Needed:** Visual polish, animation smoothness, text wrapping, and interactive feel across the 4-stage journey require live window verification via the manual Playtest Checklist recorded in `task-007`.

---

## Acceptance Criteria & Architecture Checklist

1. **Atmospheric Procedural Scene Art (`src/dnd2d/ui/scene_art.py`):** **Pass**
   - `SceneArtProvider` checks `assets/scenes/<art_id>.png` via `pathlib.Path` first and caches scaled `pygame.Surface` instances (avoiding disk I/O inside render loops).
   - Implements layered procedural `pygame-ce` backdrops with `elapsed`-driven animations for `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`, plus a deterministic `sha256`-seeded fallback for unknown `art_id` values and a `subtle=True` dark veil mode for `TavernScene`.
2. **BG3-Style Dice Showcase & Surrender Callout (`src/dnd2d/ui/dice_showcase.py`):** **Pass**
   - `DiceShowcase.start_skill_check(...)` renders the animated d20, `[ADVANTAGE]`/`[DISADVANTAGE]` badge, `d20 [X] + mod = total vs DC Y` formula, `CRITICAL SUCCESS!`/`SUCCESS!`/`CRITICAL FAILURE!`/`FAILURE!` verdicts, outcome details, and explicit `Continue [Space]` confirmation.
   - `DiceShowcase.start(...)` handles `enemy_surrender` events with a gold `SURRENDERED!` consequence callout.
3. **Branching Event Scene (`src/dnd2d/ui/event_scene.py`):** **Pass**
   - Thin presentation scene delegating all choice availability, Advantage checks, skill resolution, and journey progression to `dnd2d.core.events` (`get_available_choices`, `get_check_mode`, `resolve_choice`, `JourneyState`).
   - Renders top stage header (`Stage X/4 — <Event Title>`), story-flag counter, **Return to Tavern** escape button, animated scene art banner, wrapped narrative + last-outcome feedback card, clickable 4-member party roller strip with dynamic ability modifier and `ADV` preview, tagged choice buttons (`[ABILITY DC]`, `[ADV]`, `[FLAG:...]`, `[CLASS]`, `[COMBAT]`) with `1`–`9` keyboard shortcuts, BG3 dice overlay, and **Cavern Gate Reached!** journey summary overlay.
   - Clamps `dt` to `0.1s` in `update(dt)`.
4. **Tavern Hub, Combat Surrender UI & App Routing (`tavern_scene.py`, `combat_scene.py`, `app.py`):** **Pass**
   - `TavernScene` renders the subtle animated `tavern_hearth` backdrop via `SceneArtProvider` and provides both **Embark on Journey** (primary) and **Quick Skirmish** (secondary), both gated on `campaign.can_embark()` (`4/4` full party).
   - `CombatScene` supports `encounter_pool_id` (forwarding `pool.surrender_enemy_id` into `start_combat`), customizable `return_button_label`, gold `SURRENDERED!` floating popup, post-impact `SURRENDERED` card badge, and surrender Victory subtitle (`"An enemy surrendered! Continue to question them."`).
   - `GameApp` wires `SceneArtProvider` and full `CharCreationScene → TavernScene ↔ EventScene ↔ CombatScene` routing, calling `campaign.apply_combat_results(combat_state)`, routing Victory through `JourneyState.resolve_combat_return(...)` (honoring `on_surrender_node_id` vs `on_victory_node_id`), and returning safely to `TavernScene` on Defeat.
5. **Architecture, Smoke Tests & Repository Rules (`tests/test_smoke_ui.py`):** **Pass**
   - Core engine (`src/dnd2d/core/`) and data loader (`src/dnd2d/data_loader/`) remain 100% free of `pygame` imports (verified via AST test and file inspection).
   - Smoke tests use real headless Pygame surfaces without brittle surface/draw mocks, and `task-007` includes an honest, actionable Windows PowerShell Playtest Checklist.
   - All code, UI text, tests, and harness artifacts are strictly in English with clean, focused changes.

---

## Findings & Required Fixes

None. `task-007` is approved and marked `Complete`.
