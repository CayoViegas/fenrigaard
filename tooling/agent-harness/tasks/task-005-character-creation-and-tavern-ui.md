# Task 005 — 12-Class Geometric Sprites, Character Creation UI, Tavern Hub & Scene Manager

- **Identifier:** `task-005`
- **Parent Spec:** `tooling/agent-harness/specs/spec-003-character-creation-and-tavern-hub.md`
- **Depends On:** `task-004`
- **Status:** `Complete`
- **Verification Type:** Pygame Presentation (Headless Smoke Test + Manual Playtest Checklist)

## Scope

1. Update `src/dnd2d/ui/assets.py`:
   - Add distinct, crisp geometric `pygame-ce` placeholder emblems and color palettes for all 12 classes (`class_barbarian`, `class_bard`, `class_cleric`, `class_druid`, `class_fighter`, `class_monk`, `class_paladin`, `class_ranger`, `class_rogue`, `class_sorcerer`, `class_warlock`, `class_wizard`), preserving disk PNG lookup (`assets/sprites/<sprite_id>.png`) first.
2. Create `src/dnd2d/ui/char_creation_scene.py` (`CharCreationScene`):
   - Thin `pygame-ce` scene backed by `dnd2d.core.character_creation`.
   - Displays at `1280x720`:
     - **Hero Name** input box (keyboard typing + Backspace, default pre-filled name + clickable **Random Name** button).
     - **Race Selector** (scrollable/paginated or clean 2-column compact grid of all 16 BG3 combat-relevant races/subraces, showing racial ability bonuses & `+1 HP` if any).
     - **Class Selector** (clean 2-column or 3-column grid of all 12 classes, showing sprite preview from `AssetProvider`, Hit Die, AC, and starting actions).
     - **Ability Score Panel:**
       - Default mode: **Point Buy (27 pts)** with `-` / `+` buttons per ability, live `Remaining Points: X / 27`, and **Reset** button.
       - Secondary mode button: **"Feeling Lucky" (4d6 Drop Lowest)** — rolls 6 sets of 4d6-drop-lowest, displays the rolled values, lets the player **Re-roll** or click two abilities to swap their assigned rolled scores cleanly.
       - Live table for all 6 abilities showing `Base + Racial = Final (Mod)`.
     - **Live Hero Summary** card (sprite preview, Name, Race, Class, Level 1 HP, AC, actions list) and prominent **Enter Tavern** button (triggers `on_character_created(player_combatant)` callback).
3. Create `src/dnd2d/ui/tavern_scene.py` (`TavernScene`):
   - Thin `pygame-ce` scene backed by `CampaignState` (`dnd2d.core.party`).
   - Displays at `1280x720`:
     - Top bar: Tavern title, campaign record (`Victories: X | Defeats: Y`), **New Hero** button.
     - Left panel: **Active Party (X/4)** — player hero (locked in slot 0) + recruited companions with sprite, HP bar, AC, clickable to inspect, and **Dismiss** button for companions.
     - Center panel: **Tavern Companions (11 available)** — scrollable list (mouse wheel + Up/Down buttons) of unrecruited companions of the other classes, showing sprite, name, class, short greeting, clickable to inspect, and **Recruit** button (disabled when party is 4/4).
     - Right panel: **Character Sheet Inspector** — displays selected hero/companion's large sprite, name, race, class, HP, AC, all 6 abilities + modifiers, starting actions, and bio/greeting.
     - Bottom action bar:
       - **Long Rest** button (heals party to full HP and shows a brief status confirmation banner).
       - **Embark on Skirmish** button — **disabled** with clear text (`Need full party (X/4)`) when `not campaign.can_embark()`, and highlighted gold/green when `4/4` ready! Clicking invokes `on_embark()`.
4. Update `src/dnd2d/ui/combat_scene.py` and `src/dnd2d/ui/app.py`:
   - In `CombatScene`: accept optional `party: list[Combatant] | None = None` and `on_return_to_tavern: Callable[[CombatState], None] | None = None`. Keep full backwards compatibility when launched with `party=None`. When `on_return_to_tavern` is provided, render a **Return to Tavern** button on the Victory/Defeat outcome banner alongside **New Random Fight [R]**.
   - In `GameApp` (`src/dnd2d/ui/app.py`): act as a clean scene manager starting on `CharCreationScene`, transitioning to `TavernScene` upon hero creation, launching `CombatScene` with `campaign.prepare_combat_party()` on Embark, and returning to `TavernScene` after calling `campaign.apply_combat_results(combat_state)`.
5. Update `tests/test_smoke_ui.py`:
   - Verify `AssetProvider` generates and caches distinct surfaces for all 12 classes and all enemies.
   - Add end-to-end headless smoke test (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) covering: `CharCreationScene` (switching to Feeling Lucky & Point Buy, creating hero) → `TavernScene` (verifying Embark is blocked at 1/4, recruiting 3 companions to 4/4, inspecting, resting, embarking) → `CombatScene` (running turns and returning to `TavernScene`).
   - Record a concrete manual **Playtest Checklist** in the Verification Log.

## Acceptance Criteria

- `python -m pytest -v` passes all tests including the new end-to-end headless UI smoke tests.
- Core engine and data loader remain 100% free of `pygame` imports.
- All code, UI text, tests, and task updates are in English.

## Verification Log

- **Automated (`pytest`):**
  - Executed `python -m pytest -v` → **105 passed in 1.46s** (0 failed, 0 skipped).
  - Pure-logic and data-loader boundary verified by `test_core_and_data_loader_have_zero_pygame_imports`, `test_core_modules_do_not_import_pygame`, and `test_data_loader_modules_do_not_import_pygame`.
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`):**
  - `tests/test_smoke_ui.py::test_asset_provider_generates_and_caches_surfaces_for_all_data_sprites` verified all 12 class sprites (`class_barbarian` through `class_wizard`) render distinct geometric surfaces and cache properly, alongside all enemy sprites and disk PNG lookup (`test_asset_provider_loads_disk_png_when_present`).
  - `tests/test_smoke_ui.py::test_end_to_end_char_creation_tavern_and_combat_flow` verified full scene flow: `CharCreationScene` (Random Name, keyboard text input, race/class selection, Point Buy `+`/`-`/Reset, Feeling Lucky 4d6 re-roll + ability swap, Enter Tavern) → `TavernScene` (Embark strictly blocked at `1/4`, roster scrolling, companion inspection, recruiting 3 companions to `4/4`, Long Rest healing + status message, Embark unlocked at `4/4`) → `CombatScene` (running turns to Victory/Defeat, clicking **Return to Tavern**, syncing campaign stats & stabilizing HP ≥ 1 back in `TavernScene`).
  - `tests/test_smoke_ui.py::test_game_app_headless_loop_smoke` verified `GameApp` starts cleanly on `CharCreationScene` and ticks/renders without error.
- **User Playtest Needed:**
  - Live window visual polish, typography legibility, hover/selection feel, and end-to-end pacing at `1280x720`.

### Playtest Checklist

1. **Launch command (Windows PowerShell):**
   ```powershell
   python -m dnd2d
   ```
2. **Character Creation (`CharCreationScene`):**
   - Confirm the window opens at `1280x720` with the dark-fantasy tabletop palette matching Combat Arena.
   - Click the **Hero Name** input box, type a custom name and press Backspace, then click **Random Name** to confirm random name generation works.
   - Click through the 16 races (including **Hill Dwarf** for `+1 HP`) and all 12 classes; confirm each class displays a distinct geometric emblem sprite, Hit Die, AC, and starting actions in **Hero Summary**.
   - In default **Point Buy (27 pts)** mode, use `-` and `+` buttons to spend points, confirm `Remaining Points` updates live and **Reset** restores all base scores to `8`.
   - Click **Feeling Lucky (4d6)**, click **Re-roll 4d6**, then click two ability rows to swap their rolled values; verify `Base + Racial = Final (Mod)` and Level 1 HP update live.
   - Click **Enter Tavern** (or press `Enter`).
3. **Tavern Party Hub (`TavernScene`):**
   - Confirm **Active Party (1/4)** shows your hero in slot 0 with a `HERO` badge, and **Tavern Companions (11 available)** lists the other 11 classes (excluding your hero's class).
   - Click **Embark on Skirmish** while at `1/4` (or `2/4`, `3/4`) and confirm it is disabled (`Need full party (X/4)`) and cannot launch combat.
   - Scroll the Tavern roster with the mouse wheel and **Up**/**Dn** buttons; click companions and your hero to verify **Character Sheet** updates with sprite, race/class, HP, AC, all 6 abilities + modifiers, actions, and bio/greeting.
   - Recruit 3 companions to reach **4/4**; test **Dismiss** on one companion and re-recruit another; confirm **Embark on Skirmish** highlights gold/green when `4/4`.
   - Click **Long Rest** and confirm the confirmation status message appears.
4. **Combat & Return Loop (`CombatScene` ↔ `TavernScene`):**
   - Click **Embark on Skirmish** and confirm `CombatScene` launches with your custom hero and 3 recruited companions.
   - Finish a skirmish (Victory or Defeat) and confirm the outcome banner displays both **Return to Tavern** and **New Random Fight [R]**.
   - Click **Return to Tavern**; confirm `Victories`/`Defeats` incremented, injured or fallen party members have post-combat HP synced (fallen members stabilized at `1 HP`), and **Long Rest** restores everyone to full HP.
   - Click **New Hero** in the Tavern top bar to confirm clean return to Character Creation.
