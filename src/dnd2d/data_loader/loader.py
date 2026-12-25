"""JSON registry loader with schema and cross-reference validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dnd2d.core.dice import parse_dice
from dnd2d.core.models import (
    Action,
    ActionType,
    CharacterClass,
    CompanionTemplate,
    EncounterEntry,
    EncounterPool,
    EnemyTemplate,
    GameData,
    Race,
    TargetSide,
)
from dnd2d.core.rules import Ability, AbilityScores


def _read_json_list(data_dir: Path, filename: str) -> list[dict[str, Any]]:
    path = data_dir / filename
    if not path.is_file():
        raise ValueError(f"Missing required data file: {filename} (expected at {path})")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {filename}: {exc}") from exc

    if not isinstance(raw, list):
        raise ValueError(f"Expected a JSON array in {filename}, got {type(raw).__name__}.")

    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"Entry #{idx} in {filename} must be a JSON object.")

    return raw


def _require_str(obj: dict[str, Any], key: str, context: str) -> str:
    if key not in obj:
        raise ValueError(f"Missing required field '{key}' in {context}.")
    value = obj[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Field '{key}' in {context} must be a non-empty string.")
    return value.strip()


def _require_int(
    obj: dict[str, Any],
    key: str,
    context: str,
    *,
    min_value: int | None = None,
) -> int:
    if key not in obj:
        raise ValueError(f"Missing required field '{key}' in {context}.")
    value = obj[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Field '{key}' in {context} must be an integer.")
    if min_value is not None and value < min_value:
        raise ValueError(f"Field '{key}' in {context} must be >= {min_value}, got {value}.")
    return value


def _parse_ability(name: Any, context: str) -> Ability:
    if not isinstance(name, str):
        raise ValueError(f"Ability name in {context} must be a string, got {type(name).__name__}.")
    try:
        return Ability(name.upper())
    except ValueError as exc:
        raise ValueError(f"Unknown ability '{name}' in {context}.") from exc


def _parse_ability_scores(raw: Any, context: str) -> AbilityScores:
    if not isinstance(raw, dict):
        raise ValueError(f"Field in {context} must be an object mapping abilities to integers.")

    values: dict[str, int] = {}
    for ability in Ability:
        if ability.value not in raw:
            raise ValueError(f"Missing ability '{ability.value}' in {context}.")
        score = raw[ability.value]
        if isinstance(score, bool) or not isinstance(score, int) or score < 1:
            raise ValueError(
                f"Ability '{ability.value}' in {context} must be a positive integer, got {score!r}."
            )
        values[ability.value] = score

    return AbilityScores(**values)


def _load_races(data_dir: Path) -> dict[str, Race]:
    races: dict[str, Race] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "races.json")):
        ctx = f"races.json[{idx}]"
        race_id = _require_str(item, "id", ctx)
        if race_id in races:
            raise ValueError(f"Duplicate race id '{race_id}' in races.json.")
        name = _require_str(item, "name", f"race '{race_id}'")

        raw_bonuses = item.get("ability_bonuses")
        if not isinstance(raw_bonuses, dict):
            raise ValueError(f"Field 'ability_bonuses' in race '{race_id}' must be an object.")
        bonuses: dict[Ability, int] = {}
        for ab_name, bonus in raw_bonuses.items():
            ability = _parse_ability(ab_name, f"race '{race_id}' ability_bonuses")
            if isinstance(bonus, bool) or not isinstance(bonus, int):
                raise ValueError(
                    f"Ability bonus for '{ab_name}' in race '{race_id}' must be an integer."
                )
            bonuses[ability] = bonus

        hp_bonus = item.get("hp_bonus", 0)
        if isinstance(hp_bonus, bool) or not isinstance(hp_bonus, int) or hp_bonus < 0:
            raise ValueError(
                f"Field 'hp_bonus' in race '{race_id}' must be an integer >= 0, got {hp_bonus!r}."
            )

        description = str(item.get("description", ""))
        races[race_id] = Race(
            id=race_id,
            name=name,
            ability_bonuses=bonuses,
            hp_bonus=hp_bonus,
            description=description,
        )
    return races


def _load_actions(data_dir: Path) -> dict[str, Action]:
    actions: dict[str, Action] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "actions.json")):
        ctx = f"actions.json[{idx}]"
        action_id = _require_str(item, "id", ctx)
        if action_id in actions:
            raise ValueError(f"Duplicate action id '{action_id}' in actions.json.")

        act_ctx = f"action '{action_id}'"
        name = _require_str(item, "name", act_ctx)

        raw_type = _require_str(item, "action_type", act_ctx)
        try:
            action_type = ActionType(raw_type)
        except ValueError as exc:
            raise ValueError(f"Invalid action_type '{raw_type}' in {act_ctx}.") from exc

        raw_side = _require_str(item, "target_side", act_ctx)
        try:
            target_side = TargetSide(raw_side)
        except ValueError as exc:
            raise ValueError(f"Invalid target_side '{raw_side}' in {act_ctx}.") from exc

        ability: Ability | None = None
        if item.get("ability") is not None:
            ability = _parse_ability(item["ability"], act_ctx)

        damage_dice: str | None = item.get("damage_dice")
        if damage_dice is not None:
            try:
                parse_dice(damage_dice)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid damage_dice '{damage_dice}' in {act_ctx}: {exc}"
                ) from exc

        heal_dice: str | None = item.get("heal_dice")
        if heal_dice is not None:
            try:
                parse_dice(heal_dice)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid heal_dice '{heal_dice}' in {act_ctx}: {exc}"
                ) from exc

        attack_bonus_override = item.get("attack_bonus_override")
        if attack_bonus_override is not None and (
            isinstance(attack_bonus_override, bool) or not isinstance(attack_bonus_override, int)
        ):
            raise ValueError(f"Field 'attack_bonus_override' in {act_ctx} must be an integer.")

        auto_hit = bool(item.get("auto_hit", False))
        ac_bonus = item.get("ac_bonus", 0)
        if isinstance(ac_bonus, bool) or not isinstance(ac_bonus, int):
            raise ValueError(f"Field 'ac_bonus' in {act_ctx} must be an integer.")

        if action_type is ActionType.ATTACK and damage_dice is None:
            raise ValueError(f"Attack {act_ctx} must specify 'damage_dice'.")
        if action_type is ActionType.HEAL and heal_dice is None:
            raise ValueError(f"Heal {act_ctx} must specify 'heal_dice'.")
        if action_type is ActionType.DEFEND and ac_bonus <= 0:
            raise ValueError(f"Defend {act_ctx} must specify 'ac_bonus' > 0.")

        actions[action_id] = Action(
            id=action_id,
            name=name,
            action_type=action_type,
            target_side=target_side,
            ability=ability,
            damage_dice=damage_dice,
            heal_dice=heal_dice,
            attack_bonus_override=attack_bonus_override,
            auto_hit=auto_hit,
            ac_bonus=ac_bonus,
            description=str(item.get("description", "")),
        )
    return actions


def _load_classes(data_dir: Path, actions: dict[str, Action]) -> dict[str, CharacterClass]:
    classes: dict[str, CharacterClass] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "classes.json")):
        ctx = f"classes.json[{idx}]"
        class_id = _require_str(item, "id", ctx)
        if class_id in classes:
            raise ValueError(f"Duplicate class id '{class_id}' in classes.json.")

        cls_ctx = f"class '{class_id}'"
        name = _require_str(item, "name", cls_ctx)
        sprite_id = _require_str(item, "sprite_id", cls_ctx)
        hit_die = _require_int(item, "hit_die", cls_ctx, min_value=4)
        base_ac = _require_int(item, "base_ac", cls_ctx, min_value=1)

        if "base_abilities" not in item:
            raise ValueError(f"Missing required field 'base_abilities' in {cls_ctx}.")
        base_abilities = _parse_ability_scores(item["base_abilities"], f"{cls_ctx}.base_abilities")

        raw_prof = item.get("proficient_abilities")
        if not isinstance(raw_prof, list):
            raise ValueError(f"Field 'proficient_abilities' in {cls_ctx} must be a list.")
        proficient_abilities = tuple(
            _parse_ability(ab, f"{cls_ctx}.proficient_abilities") for ab in raw_prof
        )

        raw_actions = item.get("action_ids")
        if not isinstance(raw_actions, list) or not raw_actions:
            raise ValueError(f"Field 'action_ids' in {cls_ctx} must be a non-empty list.")
        action_ids: list[str] = []
        for aid in raw_actions:
            if not isinstance(aid, str) or aid not in actions:
                raise ValueError(f"Unknown action id '{aid}' referenced by {cls_ctx}.")
            action_ids.append(aid)

        classes[class_id] = CharacterClass(
            id=class_id,
            name=name,
            sprite_id=sprite_id,
            hit_die=hit_die,
            base_ac=base_ac,
            base_abilities=base_abilities,
            proficient_abilities=proficient_abilities,
            action_ids=tuple(action_ids),
            description=str(item.get("description", "")),
        )
    return classes


def _load_enemies(data_dir: Path, actions: dict[str, Action]) -> dict[str, EnemyTemplate]:
    enemies: dict[str, EnemyTemplate] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "enemies.json")):
        ctx = f"enemies.json[{idx}]"
        enemy_id = _require_str(item, "id", ctx)
        if enemy_id in enemies:
            raise ValueError(f"Duplicate enemy id '{enemy_id}' in enemies.json.")

        en_ctx = f"enemy '{enemy_id}'"
        name = _require_str(item, "name", en_ctx)
        sprite_id = _require_str(item, "sprite_id", en_ctx)
        max_hp = _require_int(item, "max_hp", en_ctx, min_value=1)
        ac = _require_int(item, "ac", en_ctx, min_value=1)
        attack_bonus = _require_int(item, "attack_bonus", en_ctx)

        if "abilities" not in item:
            raise ValueError(f"Missing required field 'abilities' in {en_ctx}.")
        abilities = _parse_ability_scores(item["abilities"], f"{en_ctx}.abilities")

        raw_actions = item.get("action_ids")
        if not isinstance(raw_actions, list) or not raw_actions:
            raise ValueError(f"Field 'action_ids' in {en_ctx} must be a non-empty list.")
        action_ids: list[str] = []
        for aid in raw_actions:
            if not isinstance(aid, str) or aid not in actions:
                raise ValueError(f"Unknown action id '{aid}' referenced by {en_ctx}.")
            action_ids.append(aid)

        raw_cr = item.get("cr", 0.25)
        if isinstance(raw_cr, bool) or not isinstance(raw_cr, (int, float)) or raw_cr < 0:
            raise ValueError(f"Field 'cr' in {en_ctx} must be a non-negative number.")

        enemies[enemy_id] = EnemyTemplate(
            id=enemy_id,
            name=name,
            sprite_id=sprite_id,
            max_hp=max_hp,
            ac=ac,
            abilities=abilities,
            attack_bonus=attack_bonus,
            action_ids=tuple(action_ids),
            cr=float(raw_cr),
            description=str(item.get("description", "")),
        )
    return enemies


def _load_encounters(data_dir: Path, enemies: dict[str, EnemyTemplate]) -> dict[str, EncounterPool]:
    encounters: dict[str, EncounterPool] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "encounters.json")):
        ctx = f"encounters.json[{idx}]"
        pool_id = _require_str(item, "id", ctx)
        if pool_id in encounters:
            raise ValueError(f"Duplicate encounter id '{pool_id}' in encounters.json.")

        pool_ctx = f"encounter '{pool_id}'"
        name = _require_str(item, "name", pool_ctx)
        min_enemies = _require_int(item, "min_enemies", pool_ctx, min_value=1)
        max_enemies = _require_int(item, "max_enemies", pool_ctx, min_value=1)
        if min_enemies > max_enemies:
            raise ValueError(
                f"Encounter '{pool_id}' has min_enemies ({min_enemies}) > max_enemies ({max_enemies})."
            )

        raw_entries = item.get("entries")
        if not isinstance(raw_entries, list) or not raw_entries:
            raise ValueError(f"Field 'entries' in {pool_ctx} must be a non-empty list.")

        entries: list[EncounterEntry] = []
        for e_idx, raw_entry in enumerate(raw_entries):
            if not isinstance(raw_entry, dict):
                raise ValueError(f"Entry #{e_idx} in {pool_ctx} must be a JSON object.")
            e_ctx = f"{pool_ctx}.entries[{e_idx}]"
            enemy_id = _require_str(raw_entry, "enemy_id", e_ctx)
            if enemy_id not in enemies:
                raise ValueError(f"Unknown enemy id '{enemy_id}' referenced by {e_ctx}.")
            min_count = _require_int(raw_entry, "min_count", e_ctx, min_value=1)
            max_count = _require_int(raw_entry, "max_count", e_ctx, min_value=1)
            if min_count > max_count:
                raise ValueError(
                    f"Entry {e_ctx} has min_count ({min_count}) > max_count ({max_count})."
                )
            weight = _require_int(raw_entry, "weight", e_ctx, min_value=1)
            entries.append(
                EncounterEntry(
                    enemy_id=enemy_id,
                    min_count=min_count,
                    max_count=max_count,
                    weight=weight,
                )
            )

        encounters[pool_id] = EncounterPool(
            id=pool_id,
            name=name,
            min_enemies=min_enemies,
            max_enemies=max_enemies,
            entries=tuple(entries),
            description=str(item.get("description", "")),
        )
    return encounters


def _load_companions(
    data_dir: Path,
    races: dict[str, Race],
    classes: dict[str, CharacterClass],
) -> dict[str, CompanionTemplate]:
    companions: dict[str, CompanionTemplate] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "companions.json")):
        ctx = f"companions.json[{idx}]"
        comp_id = _require_str(item, "id", ctx)
        if comp_id in companions:
            raise ValueError(f"Duplicate companion id '{comp_id}' in companions.json.")

        comp_ctx = f"companion '{comp_id}'"
        name = _require_str(item, "name", comp_ctx)
        race_id = _require_str(item, "race_id", comp_ctx)
        if race_id not in races:
            raise ValueError(f"Unknown race id '{race_id}' referenced by {comp_ctx}.")

        class_id = _require_str(item, "class_id", comp_ctx)
        if class_id not in classes:
            raise ValueError(f"Unknown class id '{class_id}' referenced by {comp_ctx}.")

        sprite_id = _require_str(item, "sprite_id", comp_ctx)
        if "abilities" not in item:
            raise ValueError(f"Missing required field 'abilities' in {comp_ctx}.")
        abilities = _parse_ability_scores(item["abilities"], f"{comp_ctx}.abilities")

        companions[comp_id] = CompanionTemplate(
            id=comp_id,
            name=name,
            race_id=race_id,
            class_id=class_id,
            sprite_id=sprite_id,
            abilities=abilities,
            bio=str(item.get("bio", "")),
            tavern_greeting=str(item.get("tavern_greeting", "")),
        )
    return companions


def load_game_data(data_dir: Path) -> GameData:
    """Load and validate all JSON game data registries from `data_dir`."""
    base_dir = Path(data_dir)
    if not base_dir.is_dir():
        raise ValueError(f"Data directory does not exist: {base_dir}")

    races = _load_races(base_dir)
    actions = _load_actions(base_dir)
    classes = _load_classes(base_dir, actions)
    enemies = _load_enemies(base_dir, actions)
    encounters = _load_encounters(base_dir, enemies)
    companions = _load_companions(base_dir, races, classes)

    return GameData(
        races=races,
        classes=classes,
        actions=actions,
        enemies=enemies,
        encounters=encounters,
        companions=companions,
    )
