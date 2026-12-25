# Spec 003 — D&D 5e Character Creation & Tavern Party Hub

- **Identifier:** `spec-003`
- **Title:** D&D 5e Character Creation & Tavern Party Hub
- **Mode:** `full` — Introduces multi-scene navigation (`CharCreationScene` ↔ `TavernScene` ↔ `CombatScene`), pure-Python D&D 5e character creation & party/campaign state, all 12 core D&D 5e classes, BG3 combat-relevant races/subraces, and a data-driven `data/companions.json` registry.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-25)

---

## Summary

Deliver **Milestone 2**: allow the player to create their own level-1 D&D 5e character choosing from all **12 core classes** (without subclasses), **BG3-inspired races and combat-relevant subraces**, and ability scores via **Point Buy (27 pts, default)** or **"Feeling Lucky" (4d6 drop lowest)**; then enter a **Tavern Hub** populated with data-driven playable companions of the other 11 classes, assemble a **full party of 4** (required before embarking), inspect character sheets, take a Long Rest, fight randomized encounters in `CombatScene`, and return to the Tavern afterward.

---

## Outcome

- Launching `python -m dnd2d` opens the **Character Creation** screen where the player builds a valid level-1 D&D 5e hero from `data/races.json` and `data/classes.json`, seeing live racial bonuses, modifiers, HP, AC, and starting actions.
- Confirming the hero enters the **Tavern Hub**, where 11 playable companions from `data/companions.json` representing the other classes wait to be browsed, inspected, and recruited.
- The player can inspect any hero/companion's full sheet, recruit/dismiss companions, take a **Long Rest** to restore HP, and click **Embark on Skirmish** once the party is **full (4/4)** to launch `CombatScene` with their custom hero and 3 recruited companions.
- After Victory or Defeat in `CombatScene`, the player can click **Return to Tavern** (syncing post-combat HP back to the Tavern and stabilizing fallen members to 1 HP so they can rest) or immediately start another fight.
- All character creation rules, Point Buy validation, 4d6-drop-lowest rolling, companion loading, and full-party enforcement live in pure Python with zero `pygame` imports and full `pytest` TDD coverage.

---

## Acceptance Criteria

1. **D&D 5e Character Creation Logic (Pure Python, `pytest`)**
   - Supports two D&D 5e SRD ability score methods (deterministic with injectable `random.Random`):
     - **Point Buy (27 points — default):** scores in `[8, 15]` with official SRD costs (`8:0, 9:1, 10:2, 11:3, 12:4, 13:5, 14:7, 15:9`), exact spent/remaining point calculation, and validation (valid when spent `<= 27` and all scores in `[8, 15]`).
     - **"Feeling Lucky" (4d6 Drop Lowest):** rolls 6 sets of `4d6` dropping the lowest die each time (returning both rolled dice and totals for display) and assigns them uniquely across the 6 abilities, with a re-roll option.
   - `build_player_character(name, race_id, class_id, base_abilities, data) -> Combatant`:
     - Applies racial `ability_bonuses` and optional racial `hp_bonus` (e.g., Hill Dwarf `+1 HP`) from `races.json`.
     - Computes level-1 `max_hp = max(1, hit_die + CON_modifier + hp_bonus)` and starting `ac` from `classes.json`.
     - Sets `sprite_id`, `action_ids`, `race_id`, `class_id`, `team="party"`, `level=1`.
     - Rejects blank names, unknown race/class IDs, or invalid scores with clear `ValueError`.
2. **Expanded Data-Driven Registries (`data/*.json` + Loader Validation, `pytest`)**
   - **`data/classes.json` (12 core classes, no subclasses):**
     - `barbarian`, `bard`, `cleric`, `druid`, `fighter`, `monk`, `paladin`, `ranger`, `rogue`, `sorcerer`, `warlock`, `wizard`.
     - Each has authentic SRD `hit_die`, `base_ac`, `base_abilities`, `proficient_abilities`, unique `sprite_id`, and 2–3 iconic actions/spells defined in `data/actions.json`.
   - **`data/races.json` (BG3 roster, including subraces ONLY when they grant distinct combat-relevant bonuses):**
     - `human` (`+1` all 6)
     - `high_elf` (`+2 DEX, +1 INT`), `wood_elf` (`+2 DEX, +1 WIS`)
     - `drow` (`+2 DEX, +1 CHA` — no redundant subraces)
     - `half_elf` (`+2 CHA, +1 DEX, +1 CON` — no redundant subraces)
     - `hill_dwarf` (`+2 CON, +1 WIS, +1 HP`), `mountain_dwarf` (`+2 CON, +2 STR`)
     - `lightfoot_halfling` (`+2 DEX, +1 CHA`), `strongheart_halfling` (`+2 DEX, +1 CON`)
     - `asmodeus_tiefling` (`+2 CHA, +1 INT`), `zariel_tiefling` (`+2 CHA, +1 STR`)
     - `forest_gnome` (`+2 INT, +1 DEX`), `rock_gnome` (`+2 INT, +1 CON`)
     - `dragonborn` (`+2 STR, +1 CHA` — no redundant color subraces)
     - `half_orc` (`+2 STR, +1 CON`)
     - `githyanki` (`+2 STR, +1 INT`)
     - Optional `hp_bonus: int = 0` supported on `Race` and validated in `loader.py`.
   - **`data/companions.json` (12 recruitable companions, 1 per class):**
     - Each entry defines `id`, `name`, `race_id`, `class_id`, `sprite_id`, `abilities`, `bio`, and `tavern_greeting`.
     - `load_game_data()` validates `companions.json` cross-references (`race_id`, `class_id`, unique IDs, valid abilities) and exposes `GameData.companions`.
3. **Campaign & Tavern Party State (Pure Python, `pytest`)**
   - `CampaignState` holds the player hero, the Tavern companion roster (automatically excluding the companion of the player's chosen class so the other 11 playable classes are in the Tavern), active party list (player always in slot 0, `max_party_size = 4`), and encounter statistics (`victories`, `defeats`).
   - Supports `recruit_companion(companion_id)`, `dismiss_companion(companion_id)`, `can_embark() -> bool` (**True only when `len(active_party) == 4`**), `long_rest()` (heals all party members to `max_hp` and clears temporary bonuses), and `apply_combat_results(combat_state)` (syncs post-combat HP back, stabilizing defeated members at `1 HP` upon returning to the Tavern).
   - Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
4. **Playable `CharCreationScene`, `TavernScene`, Geometric Sprites & Scene Transitions (`pygame-ce`)**
   - **`AssetProvider` (`src/dnd2d/ui/assets.py`):** distinct geometric `pygame-ce` placeholder emblems for all 12 classes (`class_barbarian` through `class_wizard`), still checking `assets/sprites/<sprite_id>.png` first for drop-in future art replacement.
   - **Scene Manager (`src/dnd2d/ui/app.py`):** cleanly routes `CharCreationScene` → `TavernScene` ↔ `CombatScene`.
   - **`CharCreationScene`:**
     - Character name input + **Random Name** button.
     - Scrollable/compact **Race** (16 combat-distinct BG3 races/subraces) and **Class** (12 classes) selectors with live sprite preview, racial bonuses, Hit Die, AC, and starting actions.
     - **Point Buy (27 pts)** active by default with `+`/`-` controls and remaining points indicator, plus a **"Feeling Lucky" (4d6 Drop Lowest)** toggle/button with re-roll and ability-swap assignment.
     - Live preview of `Base + Racial = Total (Mod)`, Level 1 HP, and AC; **Enter Tavern** button creates the hero and enters `TavernScene`.
   - **`TavernScene`:**
     - **Active Party (X/4)** panel showing player + recruited companions (with Dismiss button for companions).
     - **Tavern Roster** panel (scrollable list of the 11 other-class companions with sprite, class, greeting, Recruit button).
     - **Character Sheet Inspector** showing full 6 abilities + modifiers, race, class, HP, AC, actions, and bio for the selected hero/companion.
     - **Long Rest** button (heals party + feedback message) and **Embark on Skirmish** button (**disabled with clear `Party must be full (X/4)` indicator until 4/4 members are recruited**).
   - **`CombatScene` Integration:**
     - Accepts an optional `party: list[Combatant]` and `on_return_to_tavern` callback (backwards-compatible standalone).
     - Outcome banner includes **Return to Tavern** alongside **New Random Fight [R]** when launched from the Tavern.
   - Headless smoke tests (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) verify the full loop: `CharCreationScene` → `TavernScene` (blocked embark at 1/4, recruit 3 companions to 4/4, inspect, rest, embark) → `CombatScene` → Return to `TavernScene`.

---

## Proposed Plan

- **`task-004` — Expanded Data Registries, Character Creation & Party Core (`pytest` TDD):**
  - Update `src/dnd2d/core/models.py` (add `hp_bonus: int = 0` on `Race`, add `CompanionTemplate`, add `companions` to `GameData`).
  - Expand `data/races.json` (16 BG3 combat-relevant races/subraces), `data/actions.json` (iconic actions for all 12 classes), `data/classes.json` (all 12 core classes), and create `data/companions.json` (12 companions, 1 per class).
  - Update `src/dnd2d/data_loader/loader.py` to load and validate `hp_bonus` and `companions.json`.
  - Create `src/dnd2d/core/character_creation.py` (Point Buy 27 pts, Feeling Lucky 4d6-drop-lowest, `build_player_character`) and `src/dnd2d/core/party.py` (`CampaignState`, 11-companion tavern roster, recruit/dismiss, strict `4/4` `can_embark()`, `long_rest()`, `apply_combat_results()`).
  - Unit tests (`pytest` TDD): `tests/test_character_creation.py`, `tests/test_party.py`, and updated `tests/test_loader.py` + `tests/test_combat.py`.
- **`task-005` — Geometric Class Sprites, Character Creation UI, Tavern Hub & Scene Manager (`pygame-ce` Smoke + Playtest):**
  - Update `src/dnd2d/ui/assets.py` with distinct geometric placeholder emblems for all 12 classes.
  - Create `src/dnd2d/ui/char_creation_scene.py` (name input, scrollable Race & Class selectors, Point Buy default + "Feeling Lucky" 4d6 mode, live stat/HP/AC preview).
  - Create `src/dnd2d/ui/tavern_scene.py` (Active Party 4/4 panel, scrollable 11-companion Tavern roster, Character Sheet Inspector, Long Rest, full-party-gated Embark button).
  - Update `src/dnd2d/ui/combat_scene.py` (external `party` + Return to Tavern button) and `src/dnd2d/ui/app.py` (scene manager routing `CharCreationScene` → `TavernScene` ↔ `CombatScene`).
  - Expand `tests/test_smoke_ui.py` for all 12 class sprites and full end-to-end headless scene flow.
- **Verification strategy:**
  - `pytest` TDD for all pure-logic character creation, Point Buy, 4d6, loader validation of all 12 classes / 16 races / 12 companions, and full-party enforcement.
  - Headless `SDL_VIDEODRIVER=dummy` smoke tests covering all 3 scenes and transitions.
  - Manual Playtest Checklist for creating a hero, browsing the 11 companions in the Tavern, recruiting to 4/4, fighting, returning to the Tavern, and resting.

---

## Data & Extensibility Impact

- Expands `data/races.json`, `data/classes.json`, and `data/actions.json` to full 12-class / BG3 combat-relevant race coverage while preserving the exact JSON schema structure.
- Adds `data/companions.json` and `CampaignState`, giving `spec-004` (Branching Events), `spec-005` (Dungeon Mission), and `spec-006` (Progression & Save/Load) a complete party and campaign foundation.

---

## Resolved Decisions & Assumptions

- **Classes (confirmed):** All 12 core D&D 5e classes (`barbarian`, `bard`, `cleric`, `druid`, `fighter`, `monk`, `paladin`, `ranger`, `rogue`, `sorcerer`, `warlock`, `wizard`), no subclasses yet.
- **Races & Subraces (confirmed):** BG3 roster, keeping subraces strictly when they provide distinct combat-relevant bonuses (ability bonuses and/or Hill Dwarf `+1 HP`); omitting non-combat/cosmetic subrace splits.
- **Ability Allocation (confirmed):** **Point Buy (27 pts)** as default + **"Feeling Lucky" (4d6 drop lowest)** option.
- **Full Party Gate (confirmed):** Party must be **4/4** (player + 3 recruited companions) before embarking from the Tavern.
- **Art (confirmed):** Continue using `AssetProvider` geometric placeholders by `sprite_id` for all 12 classes, drop-in ready for real visual assets later.

---

## Constraints

- Python 3.11+, `pygame-ce`, `pytest`.
- Strict separation: zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- English-only repository content (code, comments, UI text, JSON data, tests, harness artifacts, Conventional Commits).
- Agent never runs `git commit` or `git push`.

---

## Non-Goals (Deferred to Later Milestones)

- Class subclasses, skill proficiency picker, backgrounds, feats, or full spellbook preparation.
- Branching narrative dungeon events and multi-room dungeon map (`spec-004` / `spec-005`).
- XP, level-up, inventory/equipment, and save/load to disk (`spec-006`).
- Tactical grid combat (future milestone with dedicated research).

---

## Open Questions

None — all material decisions for `spec-003` are resolved. Ready for explicit user approval (`Draft → Approved`).
