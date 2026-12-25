# Spec 003 — D&D 5e Character Creation & Tavern Party Hub

- **Identifier:** `spec-003`
- **Title:** D&D 5e Character Creation & Tavern Party Hub
- **Mode:** `full` — Introduces multi-scene navigation (`CharCreationScene` ↔ `TavernScene` ↔ `CombatScene`), pure-Python D&D 5e character creation & party/campaign state, and a new data-driven `data/companions.json` registry.
- **Status:** `Draft`

---

## Summary

Deliver **Milestone 2**: allow the player to create their own level-1 D&D 5e character (choosing name, race, class, and ability scores via Standard Array, Point Buy, or 4d6-drop-lowest), enter a **Tavern Hub** populated with data-driven playable companions of the other classes, recruit/dismiss party members, inspect character sheets, take a Long Rest, embark into `CombatScene` with their assembled party, and return to the Tavern afterward.

---

## Outcome

- Launching `python -m dnd2d` opens the **Character Creation** screen where the player builds a valid level-1 D&D 5e hero from `data/races.json` and `data/classes.json`, seeing live racial bonuses, modifiers, HP, AC, and starting actions.
- Confirming the hero enters the **Tavern Hub**, where playable companions from `data/companions.json` representing the other classes wait to be recruited into the party (up to 4 total party members).
- The player can inspect any hero/companion's full sheet, recruit/dismiss companions, take a **Long Rest** to restore HP, and click **Embark on Mission** to fight a randomized encounter in `CombatScene` using their custom hero and recruited party.
- After Victory or Defeat in `CombatScene`, the player can click **Return to Tavern** (bringing back post-combat HP/status, or reviving fallen party members at 1 HP upon returning so they can rest) or immediately start another fight.
- All character creation rules, Point Buy validation, 4d6-drop-lowest rolling, companion loading, and party management live in pure Python with zero `pygame` imports and full `pytest` TDD coverage.

---

## Acceptance Criteria

1. **D&D 5e Character Creation Logic (Pure Python, `pytest`)**
   - Supports three D&D 5e SRD ability score methods (deterministic with injectable `random.Random`):
     - **Standard Array:** `[15, 14, 13, 12, 10, 8]` assigned uniquely across the 6 abilities.
     - **Point Buy (27 points):** scores in `[8, 15]` with official SRD costs (`8:0, 9:1, 10:2, 11:3, 12:4, 13:5, 14:7, 15:9`), exact spent/remaining point calculation, and validation.
     - **4d6 Drop Lowest:** rolls 6 sets of `4d6` dropping the lowest die each time (returning both individual dice and totals for display) and assigns them uniquely across the 6 abilities.
   - `build_player_character(name, race_id, class_id, base_abilities, data) -> Combatant`:
     - Applies racial `ability_bonuses` from `races.json` onto base scores.
     - Computes level-1 `max_hp = max(1, hit_die + CON_modifier)` and starting `ac` from `classes.json`.
     - Sets `sprite_id`, `action_ids`, `race_id`, `class_id`, `team="party"`, `level=1`.
     - Rejects blank names, unknown race/class IDs, or invalid scores with clear `ValueError`.
2. **Data-Driven Tavern Companions (`data/companions.json` + Loader Validation, `pytest`)**
   - New `data/companions.json` defines recruitable companions for all 4 starter classes (`fighter`, `wizard`, `rogue`, `cleric`), each with `id`, `name`, `race_id`, `class_id`, `sprite_id`, `abilities`, `bio`, and `tavern_greeting`.
   - `load_game_data()` loads and validates `companions.json` (verifying valid `race_id`, valid `class_id`, unique IDs, and valid ability scores) and exposes `GameData.companions`.
3. **Campaign & Tavern Party State (Pure Python, `pytest`)**
   - `CampaignState` stores the player hero, the Tavern companion pool (automatically excluding companions of the player's own class so the Tavern holds the *other* playable classes), active party list (player always in slot 0, up to `max_party_size = 4`), and encounter statistics (`victories`, `defeats`).
   - Supports `recruit_companion(companion_id)`, `dismiss_companion(companion_id)`, `long_rest()` (heals all party members to `max_hp` and clears temporary combat bonuses), and `apply_combat_results(combat_state)` (syncs post-combat HP back to the party, stabilizing defeated members to `1 HP` upon returning to the Tavern so the player can rest and continue).
   - Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
4. **Playable `CharCreationScene`, `TavernScene` & Scene Transitions (`pygame-ce`, Headless Smoke + Manual Playtest)**
   - **Scene Manager (`src/dnd2d/ui/app.py`):** cleanly switches between `CharCreationScene`, `TavernScene`, and `CombatScene` without leaking state.
   - **`CharCreationScene`:**
     - Text input for character name (with a **Random Name** button for fast prototyping).
     - Clickable **Race** and **Class** selectors displaying descriptions, racial bonuses, sprite preview (`AssetProvider`), Hit Die, AC, and starting actions.
     - Mode tabs for **Standard Array**, **Point Buy (27 pts)**, and **Roll 4d6** with interactive assignment / `+`/`-` controls and live preview of `Base + Racial = Total (Mod)`, Level 1 HP, and AC.
     - **Enter Tavern** button creates the hero and transitions to `TavernScene`.
   - **`TavernScene`:**
     - Displays the **Active Party** panel (player + recruited companions, HP/AC bars, Dismiss button for companions).
     - Displays the **Tavern Roster** panel (unrecruited companions of the other classes, sprite, class, greeting, Recruit button).
     - Displays a **Character Sheet Inspector** for whichever party member or tavern companion is selected (6 abilities + modifiers, race, class, HP, AC, actions, bio).
     - Action buttons: **Long Rest** (heals party + feedback message), **Embark on Skirmish** (launches `CombatScene` with active party), and **New Hero** (returns to Character Creation if desired).
   - **`CombatScene` Integration:**
     - Accepts an optional `party: list[Combatant]` and `on_return_to_tavern` callback (remaining backwards-compatible when launched standalone with default starter party).
     - Outcome banner includes **Return to Tavern** alongside **New Random Fight [R]** when launched from the Tavern.
   - Headless smoke tests (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) verify the full end-to-end flow: `CharCreationScene` → `TavernScene` (inspect, recruit, rest) → `CombatScene` → Return to `TavernScene`.

---

## Proposed Plan

- **Data & Models (`task-004`):**
  - Add `CompanionTemplate` dataclass to `src/dnd2d/core/models.py` and `companions: dict[str, CompanionTemplate]` to `GameData`.
  - Create `data/companions.json` with 4 starter companions (Aldric/Fighter, Lyra/Wizard, Pip/Rogue, Bram/Cleric) and validate it in `src/dnd2d/data_loader/loader.py`.
  - Implement `src/dnd2d/core/character_creation.py` (Standard Array, Point Buy 27 pts, 4d6-drop-lowest, `build_player_character`) and `src/dnd2d/core/party.py` (`CampaignState`, tavern roster filtering by non-player classes, recruit/dismiss, `long_rest`, `apply_combat_results`).
  - Unit tests (`pytest` TDD): `tests/test_character_creation.py`, `tests/test_party.py`, plus updates to `tests/test_loader.py`.
- **UI Scenes & Navigation (`task-005`):**
  - Create `src/dnd2d/ui/char_creation_scene.py` (name input + random name, Race/Class selectors, Standard Array / Point Buy / 4d6 controls, live character preview).
  - Create `src/dnd2d/ui/tavern_scene.py` (Active Party, Tavern Companions roster, Character Sheet Inspector, Long Rest, Embark on Skirmish).
  - Update `src/dnd2d/ui/combat_scene.py` (accept external `party` + optional `on_return_to_tavern` callback & button on outcome banner) and `src/dnd2d/ui/app.py` (scene manager routing `CharCreationScene` → `TavernScene` ↔ `CombatScene`).
  - Update `tests/test_smoke_ui.py` with end-to-end headless smoke tests for the full scene loop.
- **Verification strategy:**
  - `pytest` TDD for all pure-logic character creation, Point Buy, 4d6, companion validation, and party management rules.
  - Headless `SDL_VIDEODRIVER=dummy` smoke tests for all 3 scenes and transitions.
  - Manual Playtest Checklist for creating a hero, recruiting companions in the Tavern, fighting, returning to the Tavern, and resting.

---

## Data & Extensibility Impact

- Adds `data/companions.json`, making new recruitable NPCs/companions purely data-driven (authoring a new companion requires only a JSON entry and optional sprite).
- `CampaignState` establishes the persistent campaign container that M3 (`spec-004` Branching Events), M4 (`spec-005` Dungeon Mission), and M5 (`spec-006` XP/Leveling & Save/Load) will extend.

---

## Assumptions

- **Starter Races & Classes (SRD 5.1):** Reuses the 4 races (`Human`, `Elf`, `Dwarf`, `Halfling`) and 4 classes (`Fighter`, `Wizard`, `Rogue`, `Cleric`) already defined in `data/races.json` and `data/classes.json` (easy to expand later by editing JSON).
- **Ability Allocation Methods:** Includes all 3 classic D&D 5e methods (**Standard Array**, **Point Buy 27 pts**, and **4d6 drop lowest**) in Character Creation.
- **Party Size:** Minimum 1 (player solo), maximum 4 (player + up to 3 companions from the Tavern).
- **Art:** Uses `AssetProvider` geometric placeholders by `sprite_id` across Character Creation, Tavern, and Combat (drop-in ready for real sprites later).

---

## Constraints

- Python 3.11+, `pygame-ce`, `pytest`.
- Strict separation: zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- English-only repository content (code, comments, UI text, JSON data, tests, harness artifacts, Conventional Commits).
- Agent never runs `git commit` or `git push`.

---

## Non-Goals (Deferred to Later Milestones)

- Skills proficiency checklist / backgrounds / feats / spellbook picking (can be layered onto `CharCreationScene` in future specs once M3 events and M5 progression exist).
- Branching narrative dungeon events and multi-room dungeon map (`spec-004` / `spec-005`).
- XP, level-up, inventory/equipment, and save/load to disk (`spec-006`).
- Tactical grid combat (future milestone with dedicated research).

---

## Open Questions

1. **Starter Races & Classes:** Keep the 4 races (`Human`, `Elf`, `Dwarf`, `Halfling`) and 4 classes (`Fighter`, `Wizard`, `Rogue`, `Cleric`) already in `data/` for this milestone, or add more SRD 5.1 options right now?
2. **Ability Allocation Methods:** Keep all 3 classic D&D 5e methods (**Standard Array**, **Point Buy 27 pts**, and **4d6 drop lowest**) in Character Creation, or simplify to just one or two?
