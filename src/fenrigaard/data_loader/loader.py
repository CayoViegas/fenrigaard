"""JSON registry loader with schema and cross-reference validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fenrigaard.core.dice import parse_dice
from fenrigaard.core.models import (
    Action,
    ActionType,
    CharacterClass,
    CompanionTemplate,
    EncounterEntry,
    EncounterPool,
    EnemyTemplate,
    EventCheck,
    EventChoice,
    EventEffect,
    EventNode,
    EventOutcome,
    GameData,
    NarrativeEvent,
    Race,
    TargetSide,
)
from fenrigaard.core.rules import Ability, AbilityScores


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
        playable = item.get("playable")
        if not isinstance(playable, bool):
            raise ValueError(f"Field 'playable' in {cls_ctx} must be a boolean.")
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
            playable=playable,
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

        surrender_enemy_id = item.get("surrender_enemy_id")
        if surrender_enemy_id is not None:
            if not isinstance(surrender_enemy_id, str) or not surrender_enemy_id.strip():
                raise ValueError(
                    f"Field 'surrender_enemy_id' in {pool_ctx} must be a non-empty string or null."
                )
            surrender_enemy_id = surrender_enemy_id.strip()
            if surrender_enemy_id not in enemies:
                raise ValueError(
                    f"Unknown surrender_enemy_id '{surrender_enemy_id}' referenced by {pool_ctx}."
                )

        encounters[pool_id] = EncounterPool(
            id=pool_id,
            name=name,
            min_enemies=min_enemies,
            max_enemies=max_enemies,
            entries=tuple(entries),
            description=str(item.get("description", "")),
            surrender_enemy_id=surrender_enemy_id,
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


def _parse_str_tuple(
    obj: dict[str, Any],
    key: str,
    context: str,
    *,
    valid_ids: set[str] | None = None,
) -> tuple[str, ...]:
    raw = obj.get(key)
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"Field '{key}' in {context} must be a list of strings.")
    result: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError(f"Field '{key}' in {context} must contain non-empty strings.")
        cleaned = entry.strip()
        if valid_ids is not None and cleaned not in valid_ids:
            raise ValueError(f"Unknown reference '{cleaned}' in {context}.{key}.")
        result.append(cleaned)
    return tuple(result)


def _parse_event_effect(raw: Any, context: str) -> EventEffect:
    if raw is None:
        return EventEffect()
    if not isinstance(raw, dict):
        raise ValueError(f"Field 'effects' in {context} must be a JSON object.")

    hp_delta_actor = raw.get("hp_delta_actor", 0)
    if isinstance(hp_delta_actor, bool) or not isinstance(hp_delta_actor, int):
        raise ValueError(f"Field 'hp_delta_actor' in {context}.effects must be an integer.")

    hp_delta_party = raw.get("hp_delta_party", 0)
    if isinstance(hp_delta_party, bool) or not isinstance(hp_delta_party, int):
        raise ValueError(f"Field 'hp_delta_party' in {context}.effects must be an integer.")

    set_flags = _parse_str_tuple(raw, "set_flags", f"{context}.effects")
    clear_flags = _parse_str_tuple(raw, "clear_flags", f"{context}.effects")
    return EventEffect(
        hp_delta_actor=hp_delta_actor,
        hp_delta_party=hp_delta_party,
        set_flags=set_flags,
        clear_flags=clear_flags,
    )


def _parse_optional_node_ref(
    obj: dict[str, Any],
    key: str,
    context: str,
    node_ids: set[str],
) -> str | None:
    raw = obj.get(key)
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"Field '{key}' in {context} must be a non-empty string or null.")
    cleaned = raw.strip()
    if cleaned not in node_ids:
        raise ValueError(f"Unknown node id '{cleaned}' referenced by {context}.{key}.")
    return cleaned


def _parse_event_outcome(
    raw: Any,
    context: str,
    node_ids: set[str],
    encounter_ids: set[str],
) -> EventOutcome:
    if not isinstance(raw, dict):
        raise ValueError(f"Outcome in {context} must be a JSON object.")

    outcome_text = _require_str(raw, "outcome_text", context)
    next_node_id = _parse_optional_node_ref(raw, "next_node_id", context, node_ids)
    effects = _parse_event_effect(raw.get("effects"), context)

    trigger_combat_pool_id = raw.get("trigger_combat_pool_id")
    if trigger_combat_pool_id is not None:
        if not isinstance(trigger_combat_pool_id, str) or not trigger_combat_pool_id.strip():
            raise ValueError(
                f"Field 'trigger_combat_pool_id' in {context} must be a non-empty string or null."
            )
        trigger_combat_pool_id = trigger_combat_pool_id.strip()
        if trigger_combat_pool_id not in encounter_ids:
            raise ValueError(
                f"Unknown encounter pool id '{trigger_combat_pool_id}' referenced by {context}."
            )

    on_victory_node_id = _parse_optional_node_ref(raw, "on_victory_node_id", context, node_ids)
    on_surrender_node_id = _parse_optional_node_ref(raw, "on_surrender_node_id", context, node_ids)

    return EventOutcome(
        next_node_id=next_node_id,
        outcome_text=outcome_text,
        effects=effects,
        trigger_combat_pool_id=trigger_combat_pool_id,
        on_victory_node_id=on_victory_node_id,
        on_surrender_node_id=on_surrender_node_id,
    )


def _load_events(
    data_dir: Path,
    races: dict[str, Race],
    classes: dict[str, CharacterClass],
    encounters: dict[str, EncounterPool],
) -> tuple[dict[str, NarrativeEvent], tuple[str, ...]]:
    path = data_dir / "events.json"
    if not path.is_file():
        raise ValueError(f"Missing required data file: events.json (expected at {path})")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in events.json: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in events.json, got {type(raw).__name__}.")

    raw_events = raw.get("events")
    if not isinstance(raw_events, list) or not raw_events:
        raise ValueError("Field 'events' in events.json must be a non-empty list.")

    class_ids = set(classes.keys())
    race_ids = set(races.keys())
    encounter_ids = set(encounters.keys())

    events: dict[str, NarrativeEvent] = {}
    for ev_idx, ev_item in enumerate(raw_events):
        if not isinstance(ev_item, dict):
            raise ValueError(f"Entry #{ev_idx} in events.json.events must be a JSON object.")
        ev_id = _require_str(ev_item, "id", f"events.json.events[{ev_idx}]")
        if ev_id in events:
            raise ValueError(f"Duplicate event id '{ev_id}' in events.json.")

        ev_ctx = f"event '{ev_id}'"
        title = _require_str(ev_item, "title", ev_ctx)
        entry_node_id = _require_str(ev_item, "entry_node_id", ev_ctx)

        raw_nodes = ev_item.get("nodes")
        if not isinstance(raw_nodes, list) or not raw_nodes:
            raise ValueError(f"Field 'nodes' in {ev_ctx} must be a non-empty list.")

        # First pass: collect unique node IDs for intra-event cross-reference checks.
        node_ids: set[str] = set()
        for n_idx, n_item in enumerate(raw_nodes):
            if not isinstance(n_item, dict):
                raise ValueError(f"Node #{n_idx} in {ev_ctx} must be a JSON object.")
            nid = _require_str(n_item, "id", f"{ev_ctx}.nodes[{n_idx}]")
            if nid in node_ids:
                raise ValueError(f"Duplicate node id '{nid}' in {ev_ctx}.")
            node_ids.add(nid)

        if entry_node_id not in node_ids:
            raise ValueError(
                f"Unknown entry_node_id '{entry_node_id}' referenced by {ev_ctx}."
            )

        # Second pass: parse full nodes, choices, checks, and outcomes.
        nodes: dict[str, EventNode] = {}
        for n_item in raw_nodes:
            nid = n_item["id"].strip()
            node_ctx = f"{ev_ctx}.node '{nid}'"
            node_title = _require_str(n_item, "title", node_ctx)
            art_id = _require_str(n_item, "art_id", node_ctx)
            text = _require_str(n_item, "text", node_ctx)

            speaker = n_item.get("speaker")
            if speaker is not None and (not isinstance(speaker, str) or not speaker.strip()):
                raise ValueError(f"Field 'speaker' in {node_ctx} must be a non-empty string or null.")
            if isinstance(speaker, str):
                speaker = speaker.strip()

            is_terminal = n_item.get("is_terminal", False)
            if not isinstance(is_terminal, bool):
                raise ValueError(f"Field 'is_terminal' in {node_ctx} must be a boolean.")

            backdrop = n_item.get("backdrop", False)
            if not isinstance(backdrop, bool):
                raise ValueError(f"Field 'backdrop' in {node_ctx} must be a boolean.")

            raw_choices = n_item.get("choices", [])
            if not isinstance(raw_choices, list):
                raise ValueError(f"Field 'choices' in {node_ctx} must be a list.")

            choices: list[EventChoice] = []
            seen_choice_ids: set[str] = set()
            for c_idx, c_item in enumerate(raw_choices):
                if not isinstance(c_item, dict):
                    raise ValueError(f"Choice #{c_idx} in {node_ctx} must be a JSON object.")
                cid = _require_str(c_item, "id", f"{node_ctx}.choices[{c_idx}]")
                if cid in seen_choice_ids:
                    raise ValueError(f"Duplicate choice id '{cid}' in {node_ctx}.")
                seen_choice_ids.add(cid)

                c_ctx = f"{node_ctx}.choice '{cid}'"
                label = _require_str(c_item, "label", c_ctx)
                description = str(c_item.get("description", ""))

                required_flags = _parse_str_tuple(c_item, "required_flags", c_ctx)
                forbidden_flags = _parse_str_tuple(c_item, "forbidden_flags", c_ctx)
                required_classes = _parse_str_tuple(
                    c_item, "required_classes", c_ctx, valid_ids=class_ids
                )
                required_races = _parse_str_tuple(
                    c_item, "required_races", c_ctx, valid_ids=race_ids
                )

                has_check = c_item.get("check") is not None
                has_outcome = c_item.get("outcome") is not None
                if has_check == has_outcome:
                    raise ValueError(
                        f"Choice '{cid}' in {node_ctx} must define exactly one of 'check' or 'outcome'."
                    )

                parsed_check: EventCheck | None = None
                parsed_outcome: EventOutcome | None = None
                if has_check:
                    raw_check = c_item["check"]
                    if not isinstance(raw_check, dict):
                        raise ValueError(f"Field 'check' in {c_ctx} must be a JSON object.")
                    chk_ctx = f"{c_ctx}.check"
                    ability = _parse_ability(raw_check.get("ability"), chk_ctx)
                    dc = _require_int(raw_check, "dc", chk_ctx, min_value=1)
                    if "success" not in raw_check:
                        raise ValueError(f"Missing required field 'success' in {chk_ctx}.")
                    if "failure" not in raw_check:
                        raise ValueError(f"Missing required field 'failure' in {chk_ctx}.")
                    success = _parse_event_outcome(
                        raw_check["success"], f"{chk_ctx}.success", node_ids, encounter_ids
                    )
                    failure = _parse_event_outcome(
                        raw_check["failure"], f"{chk_ctx}.failure", node_ids, encounter_ids
                    )
                    critical_success = (
                        _parse_event_outcome(
                            raw_check["critical_success"],
                            f"{chk_ctx}.critical_success",
                            node_ids,
                            encounter_ids,
                        )
                        if raw_check.get("critical_success") is not None
                        else None
                    )
                    critical_failure = (
                        _parse_event_outcome(
                            raw_check["critical_failure"],
                            f"{chk_ctx}.critical_failure",
                            node_ids,
                            encounter_ids,
                        )
                        if raw_check.get("critical_failure") is not None
                        else None
                    )
                    advantage_classes = _parse_str_tuple(
                        raw_check, "advantage_classes", chk_ctx, valid_ids=class_ids
                    )
                    advantage_races = _parse_str_tuple(
                        raw_check, "advantage_races", chk_ctx, valid_ids=race_ids
                    )
                    advantage_flags = _parse_str_tuple(raw_check, "advantage_flags", chk_ctx)
                    parsed_check = EventCheck(
                        ability=ability,
                        dc=dc,
                        success=success,
                        failure=failure,
                        critical_success=critical_success,
                        critical_failure=critical_failure,
                        advantage_classes=advantage_classes,
                        advantage_races=advantage_races,
                        advantage_flags=advantage_flags,
                    )
                else:
                    parsed_outcome = _parse_event_outcome(
                        c_item["outcome"], f"{c_ctx}.outcome", node_ids, encounter_ids
                    )

                choices.append(
                    EventChoice(
                        id=cid,
                        label=label,
                        description=description,
                        required_flags=required_flags,
                        forbidden_flags=forbidden_flags,
                        required_classes=required_classes,
                        required_races=required_races,
                        check=parsed_check,
                        outcome=parsed_outcome,
                    )
                )

            nodes[nid] = EventNode(
                id=nid,
                title=node_title,
                art_id=art_id,
                text=text,
                choices=tuple(choices),
                speaker=speaker,
                is_terminal=is_terminal,
                backdrop=backdrop,
            )

        events[ev_id] = NarrativeEvent(
            id=ev_id,
            title=title,
            entry_node_id=entry_node_id,
            nodes=nodes,
        )

    journey_order = _parse_str_tuple(
        raw, "journey_order", "events.json", valid_ids=set(events.keys())
    )
    if not journey_order:
        raise ValueError("Field 'journey_order' in events.json must be a non-empty list.")

    return events, journey_order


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
    events, journey_order = _load_events(base_dir, races, classes, encounters)

    return GameData(
        races=races,
        classes=classes,
        actions=actions,
        enemies=enemies,
        encounters=encounters,
        companions=companions,
        events=events,
        journey_order=journey_order,
    )
