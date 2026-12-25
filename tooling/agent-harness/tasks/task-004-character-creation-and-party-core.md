# Task 004 — Expanded 12-Class / BG3 Race Registries, Character Creation & Party Core

- **Identifier:** `task-004`
- **Parent Spec:** `tooling/agent-harness/specs/spec-003-character-creation-and-tavern-hub.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

## Scope

1. Update `src/dnd2d/core/models.py`:
   - Add `hp_bonus: int = 0` to `Race`.
   - Add `CompanionTemplate` dataclass (`id`, `name`, `race_id`, `class_id`, `sprite_id`, `abilities: AbilityScores`, `bio: str`, `tavern_greeting: str`).
   - Add `companions: dict[str, CompanionTemplate] = field(default_factory=dict)` to `GameData` (preserving compatibility with existing minimal loader tests if `companions.json` is added to them).
2. Expand JSON registries under `data/` (English, clean, SRD 5.1 accurate):
   - `data/races.json` (16 combat-relevant BG3 races/subraces):
     - `human` (`+1` all 6), `high_elf` (`+2 DEX, +1 INT`), `wood_elf` (`+2 DEX, +1 WIS`), `drow` (`+2 DEX, +1 CHA`), `half_elf` (`+2 CHA, +1 DEX, +1 CON`), `hill_dwarf` (`+2 CON, +1 WIS, hp_bonus: 1`), `mountain_dwarf` (`+2 CON, +2 STR`), `lightfoot_halfling` (`+2 DEX, +1 CHA`), `strongheart_halfling` (`+2 DEX, +1 CON`), `asmodeus_tiefling` (`+2 CHA, +1 INT`), `zariel_tiefling` (`+2 CHA, +1 STR`), `forest_gnome` (`+2 INT, +1 DEX`), `rock_gnome` (`+2 INT, +1 CON`), `dragonborn` (`+2 STR, +1 CHA`), `half_orc` (`+2 STR, +1 CON`), `githyanki` (`+2 STR, +1 INT`).
   - `data/actions.json`: keep all existing enemy & 4-class actions, and add iconic level-1 actions/spells for the 8 new classes (`barbarian`, `bard`, `druid`, `monk`, `paladin`, `ranger`, `sorcerer`, `warlock`) using existing `action_type` (`attack`, `heal`, `defend`) and `target_side` (`enemy`, `ally`, `self`).
   - `data/classes.json`: all 12 core classes (`barbarian`, `bard`, `cleric`, `druid`, `fighter`, `monk`, `paladin`, `ranger`, `rogue`, `sorcerer`, `warlock`, `wizard`), each with authentic `hit_die`, `base_ac`, `base_abilities`, `proficient_abilities`, unique `sprite_id` (`class_<id>`), and 2–3 `action_ids`.
   - `data/companions.json`: 12 recruitable companions (one per class: e.g., Aldric/Fighter, Lyra/Wizard, Pip/Rogue, Bram/Cleric, plus 8 memorable companions for Barbarian, Bard, Druid, Monk, Paladin, Ranger, Sorcerer, Warlock), each referencing valid `race_id`, `class_id`, `sprite_id`, `abilities`, `bio`, and `tavern_greeting`.
3. Update `src/dnd2d/data_loader/loader.py`:
   - Parse optional `hp_bonus` (default `0`, must be int `>= 0`) on races.
   - Load and validate `data/companions.json` (required file, unique IDs, valid `race_id` in races, valid `class_id` in classes, valid `abilities`, non-empty `name`/`sprite_id`).
   - Update `src/dnd2d/core/combat.py` `build_starter_party()` so it still works cleanly with the new `races.json` IDs (e.g., `human`, `high_elf`, `lightfoot_halfling`, `hill_dwarf` — or reading from `companions.json` if appropriate while preserving existing `test_combat.py` assertions!). Check `tests/test_combat.py` and `tests/test_loader.py` carefully so no existing behavior breaks unexpectedly.
4. Implement `src/dnd2d/core/character_creation.py` (pure Python, zero `pygame`):
   - `POINT_BUY_BUDGET = 27`, `POINT_BUY_MIN = 8`, `POINT_BUY_MAX = 15`, `POINT_BUY_COSTS = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}`.
   - `default_point_buy_scores() -> AbilityScores` (all 8s, 27 points remaining).
   - `point_buy_cost(scores: AbilityScores) -> int` (raises `ValueError` if any score outside `[8, 15]`).
   - `point_buy_remaining(scores: AbilityScores) -> int`.
   - `is_valid_point_buy(scores: AbilityScores) -> bool`.
   - `RolledAbilitySet` dataclass (`rolls: tuple[tuple[int, int, int, int], ...]`, `totals: tuple[int, ...]`) and `roll_4d6_drop_lowest(rng: random.Random | None = None) -> RolledAbilitySet`.
   - `build_player_character(name: str, race_id: str, class_id: str, base_abilities: AbilityScores, data: GameData) -> Combatant`:
     - Validates non-empty stripped `name`, valid `race_id` & `class_id`, all base abilities in `[3, 20]`.
     - Applies racial `ability_bonuses` and `hp_bonus`.
     - Computes `max_hp = max(1, cls.hit_die + final_abilities.modifier(Ability.CON) + race.hp_bonus)`.
     - Returns level-1 `Combatant` (`id="player"`, `team="party"`, `ac=cls.base_ac`, `action_ids=cls.action_ids`, `sprite_id=cls.sprite_id`, `race_id=race_id`, `class_id=class_id`).
   - `build_companion_combatant(companion: CompanionTemplate, data: GameData) -> Combatant`: builds a level-1 `Combatant` from `CompanionTemplate` + its race/class data.
5. Implement `src/dnd2d/core/party.py` (pure Python, zero `pygame`):
   - `MAX_PARTY_SIZE = 4`
   - `CampaignState` dataclass + factory `create_campaign(player: Combatant, data: GameData) -> CampaignState`:
     - Populates `tavern_companions` with `Combatant` instances built from all `data.companions` whose `class_id != player.class_id` (so the other 11 playable classes wait in the Tavern!).
     - Initializes `active_party = [player]`, `victories = 0`, `defeats = 0`.
   - Methods on `CampaignState`:
     - `can_embark() -> bool`: returns `len(self.active_party) == MAX_PARTY_SIZE`.
     - `recruit_companion(companion_id: str) -> Combatant`: moves companion from Tavern into `active_party` (raises `ValueError` if party is full or companion not found/already recruited).
     - `dismiss_companion(companion_id: str) -> Combatant`: removes a recruited companion from `active_party` back to Tavern (cannot dismiss the player hero!).
     - `long_rest() -> None`: restores `hp = max_hp` and `temp_ac_bonus = 0` for all `active_party` members.
     - `prepare_combat_party() -> list[Combatant]`: returns combat-ready copies of `active_party` (requires `can_embark()`).
     - `apply_combat_results(combat_state: CombatState) -> None`: updates `victories`/`defeats` and syncs post-combat HP back to `active_party` (stabilizing any defeated `0 HP` party member to `1 HP` upon returning to the Tavern so they can rest).
6. Write thorough `pytest` TDD unit tests:
   - `tests/test_character_creation.py`
   - `tests/test_party.py`
   - Update `tests/test_loader.py` (validate all 12 classes, 16 races, 12 companions + broken `companions.json` error cases).

## Acceptance Criteria

- `python -m pytest -v` passes all existing and new tests cleanly.
- Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- All files, code, JSON data, comments, and tests are in English.

## Verification Log

- **Automated (`pytest`):** Executed `python -m pytest -v` — **104 passed in 1.18s** (including new tests in `tests/test_character_creation.py`, `tests/test_party.py`, expanded `tests/test_loader.py`, updated `tests/test_combat.py`, and existing `tests/test_smoke_ui.py`).
- **Simulation vs. Presentation Boundary:** Verified via AST tests (`test_core_and_data_loader_have_zero_pygame_imports` and `test_data_loader_modules_do_not_import_pygame`) that `src/dnd2d/core/` and `src/dnd2d/data_loader/` contain zero `pygame` imports.
- **Data Registries Validated:** Real `data/races.json` (16 BG3 combat-relevant races/subraces including `hill_dwarf` `hp_bonus: 1`), `data/classes.json` (all 12 core D&D 5e classes), `data/actions.json` (37 actions covering enemies and all 12 classes), and `data/companions.json` (12 companions, 1 per class) all pass schema and cross-reference validation.
