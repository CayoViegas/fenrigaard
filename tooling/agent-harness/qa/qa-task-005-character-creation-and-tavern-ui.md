# QA Review — Task 005: 12-Class Geometric Sprites, Character Creation UI, Tavern Hub & Scene Manager

- **Task:** `tooling/agent-harness/tasks/task-005-character-creation-and-tavern-ui.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-003-character-creation-and-tavern-hub.md`
- **Role:** `qa-reviewer`
- **Verdict:** **Pass**

---

## Independent Verification Summary

- **Automated (`pytest`):** Executed `python -m pytest -v` independently → **105 passed in 1.64s** (0 failed, 0 skipped).
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`):** All 7 tests in `tests/test_smoke_ui.py` passed using real dummy-driver `pygame-ce` surfaces (no fake `Surface` or `pygame.draw` mocks).
- **User Playtest Needed:** Visual polish, typography legibility, layout spacing, hover/selection feedback, and live feel at `1280x720` remain delegated to the user via the Playtest Checklist in `task-005`.

---

## Acceptance Criteria & Architecture Checklist

1. **12-Class Geometric Sprites (`src/dnd2d/ui/assets.py`) — Pass**
   - All 12 core classes (`class_barbarian` through `class_wizard`) have distinct geometric emblems, palettes, and initials in `_KNOWN_STYLES` and `_draw_shape`.
   - Disk PNG lookup (`assets/sprites/<sprite_id>.png`) still runs before geometric fallback and caches surfaces by `(sprite_id, size)` using `pathlib.Path`.
   - Verified by `test_asset_provider_generates_and_caches_surfaces_for_all_data_sprites` (12 distinct RGBA outputs) and `test_asset_provider_loads_disk_png_when_present`.

2. **Character Creation Scene (`src/dnd2d/ui/char_creation_scene.py`) — Pass**
   - Thin presentation scene delegating all Point Buy, 4d6-drop-lowest, and level-1 hero construction rules to `dnd2d.core.character_creation`.
   - Supports Hero Name typing + Backspace + Random Name, compact 16-race selector (with scroll fallback for future data additions), 12-class selector with live sprite previews, default Point Buy (27 pts) with `-`/`+`/Reset, secondary Feeling Lucky (4d6 drop lowest) with Re-roll and two-click ability swap, live `Base + Racial = Final (Mod)` table, Hero Summary (HP/AC/Initiative/Actions), and Enter Tavern submission.
   - Clamps `dt` (`_MAX_DT = 0.1`) for cursor animation.

3. **Tavern Hub Scene (`src/dnd2d/ui/tavern_scene.py`) — Pass**
   - Thin presentation scene backed by `dnd2d.core.party.CampaignState`.
   - Renders Top Bar (title, Victories/Defeats record, New Hero button), Active Party (`X/4` with player locked in slot 0 and Dismiss buttons on companions), scrollable Tavern Companions roster (mouse wheel, `Up`/`Dn` buttons, arrow keys, Recruit buttons disabled at `4/4`), Character Sheet Inspector (sprite, HP/AC, 6 abilities + modifiers, actions, bio/greeting), Long Rest with status confirmation, and strictly gated Embark on Skirmish (`Need full party (X/4)` until `campaign.can_embark()` is True).
   - Clamps `dt` (`_MAX_DT = 0.1`) for transient status banner decay.

4. **Combat Integration & Scene Manager (`src/dnd2d/ui/combat_scene.py`, `src/dnd2d/ui/app.py`) — Pass**
   - `CombatScene` accepts optional `party` and `on_return_to_tavern` while keeping standalone `party=None` backwards compatibility.
   - Outcome banner displays **Return to Tavern** alongside **New Random Fight [R]** when launched from the Tavern and forwards `CombatState` back on click.
   - `GameApp` cleanly manages `CharCreationScene` → `TavernScene` ↔ `CombatScene` transitions, syncing results via `campaign.apply_combat_results(combat_state)` and supporting `New Hero` resets.

5. **Pure-Logic Boundary, Code Quality & Repository Rules — Pass**
   - Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/` (verified by AST tests across 3 test modules).
   - No hardcoded class/race rules in UI loops; data-driven from `GameData`.
   - All source code, comments, UI text, tests, and harness artifacts are written in English.
   - No unrelated file churn; Playtest Checklist in `task-005` is concrete and accurate for Windows PowerShell.

---

## Findings

No blocking defects or required fixes identified. Task `task-005` is approved and transitioned to `Complete`.
