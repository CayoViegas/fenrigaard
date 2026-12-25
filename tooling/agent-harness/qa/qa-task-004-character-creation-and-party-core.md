# QA Report — Task 004: Expanded 12-Class / BG3 Race Registries, Character Creation & Party Core

- **Task:** `tooling/agent-harness/tasks/task-004-character-creation-and-party-core.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-003-character-creation-and-tavern-hub.md`
- **Reviewer Role:** `qa-reviewer`
- **Verdict:** **Pass**

---

## Independent Verification Summary

- **Automated (`pytest`):** Executed `python -m pytest -v` independently — **104 passed in 1.18s** (0 failures, 0 skipped).
- **Pure-Logic vs. `pygame-ce` Boundary:** Verified via code inspection and AST tests (`test_core_and_data_loader_have_zero_pygame_imports`, `test_data_loader_modules_do_not_import_pygame`) that `src/dnd2d/core/` and `src/dnd2d/data_loader/` have zero `pygame` imports.
- **English-Only Repository Rule:** Verified all modified/created Python modules, docstrings, comments, JSON data files, and tests are written cleanly in English.
- **Scope & Minimality:** Changes are strictly scoped to `task-004` with no unrelated churn or speculative complexity.

---

## Acceptance Criteria Checklist

1. **Domain Models (`src/dnd2d/core/models.py`):**
   - `Race.hp_bonus: int = 0` added. **Pass.**
   - `CompanionTemplate` frozen dataclass added with all required fields (`id`, `name`, `race_id`, `class_id`, `sprite_id`, `abilities`, `bio`, `tavern_greeting`). **Pass.**
   - `GameData.companions: dict[str, CompanionTemplate]` added with default empty dict. **Pass.**
2. **Expanded Data-Driven Registries (`data/*.json`):**
   - `data/races.json`: All 16 combat-relevant BG3 races/subraces present with exact SRD ability bonuses and `hill_dwarf` `hp_bonus: 1`. **Pass.**
   - `data/classes.json`: All 12 core D&D 5e classes (`barbarian`, `bard`, `cleric`, `druid`, `fighter`, `monk`, `paladin`, `ranger`, `rogue`, `sorcerer`, `warlock`, `wizard`) present with authentic `hit_die`, `base_ac`, `base_abilities`, `proficient_abilities`, unique `class_<id>` `sprite_id`, and 3 actions each. **Pass.**
   - `data/actions.json`: All existing enemy and 4-class actions preserved; iconic level-1 actions added for all 8 new classes using existing `action_type` and `target_side` enums. **Pass.**
   - `data/companions.json`: 12 recruitable companions (1 per playable class) with valid cross-references, abilities, bios, and tavern greetings. **Pass.**
3. **Loader & Combat Compatibility (`src/dnd2d/data_loader/loader.py`, `src/dnd2d/core/combat.py`):**
   - `loader.py` validates optional `hp_bonus` (non-negative int, rejects bool/negative) and required `companions.json` (unique IDs, valid `race_id`, valid `class_id`, valid `abilities`, non-empty `name`/`sprite_id`). **Pass.**
   - `build_starter_party()` updated to match new race IDs (`human`, `high_elf`, `lightfoot_halfling`, `hill_dwarf`) and incorporates `race.hp_bonus`. **Pass.**
4. **Character Creation Core (`src/dnd2d/core/character_creation.py`):**
   - Official SRD Point Buy (`POINT_BUY_BUDGET = 27`, `[8, 15]`, exact cost table) with `default_point_buy_scores`, `point_buy_cost`, `point_buy_remaining`, and `is_valid_point_buy`. **Pass.**
   - Deterministic "Feeling Lucky" `roll_4d6_drop_lowest(rng)` returning `RolledAbilitySet(rolls, totals)`. **Pass.**
   - `build_player_character()` and `build_companion_combatant()` validate inputs, apply racial `ability_bonuses` and `hp_bonus`, compute `max_hp = max(1, hit_die + CON_mod + hp_bonus)`, and construct level-1 `Combatant` instances. **Pass.**
5. **Campaign & Tavern Party Core (`src/dnd2d/core/party.py`):**
   - `create_campaign()` excludes the player's class from `tavern_companions`, leaving the other 11 playable classes in the Tavern. **Pass.**
   - `can_embark()` strictly enforces `len(active_party) == 4` (`MAX_PARTY_SIZE`). **Pass.**
   - `recruit_companion()`, `dismiss_companion()` (protecting player), `long_rest()`, `prepare_combat_party()` (isolated copies, gated by `can_embark()`), and `apply_combat_results()` (tracks victories/defeats, syncs HP, stabilizes `0 HP` to `1 HP`, clears `temp_ac_bonus`) all behave as specified. **Pass.**
6. **Unit Tests (`tests/test_character_creation.py`, `tests/test_party.py`, `tests/test_loader.py`, `tests/test_combat.py`):**
   - Meaningful deterministic `pytest` coverage across Point Buy, 4d6-drop-lowest, player/companion building, loader error handling, 11-companion exclusion, 4/4 embark gate, long rest, and combat HP sync. **Pass.**

---

## Non-Blocking Notes

- In `tests/test_character_creation.py`, `test_build_player_character_clamps_minimum_hp_to_one` uses `wizard` (`hit_die=6`) with `CON=3` (`-4`), yielding `max_hp=2` rather than actually hitting the `max(1, ...)` clamp floor (which would require a `hit_die=4` fixture). The implementation `max(1, char_class.hit_die + final_abilities.modifier(Ability.CON) + race.hp_bonus)` is verified correct by inspection.

---

## Decision

Task `task-004` meets all acceptance criteria and architecture invariants. Status updated to **Complete**.
