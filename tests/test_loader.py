"""Unit tests for the JSON game data loader and real data file validation."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from fenrigaard.core.models import ActionType, GameData, TargetSide
from fenrigaard.core.rules import Ability
from fenrigaard.data_loader.loader import load_game_data

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA_DIR = REPO_ROOT / "data"


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _create_valid_data_dir(tmp_path: Path) -> Path:
    _write_json(
        tmp_path / "races.json",
        [
            {
                "id": "human",
                "name": "Human",
                "ability_bonuses": {"STR": 1, "DEX": 1},
                "description": "Versatile.",
            }
        ],
    )
    _write_json(
        tmp_path / "actions.json",
        [
            {
                "id": "slash",
                "name": "Slash",
                "action_type": "attack",
                "target_side": "enemy",
                "ability": "STR",
                "damage_dice": "1d8",
                "description": "A melee strike.",
            },
            {
                "id": "mend",
                "name": "Mend",
                "action_type": "heal",
                "target_side": "ally",
                "ability": "WIS",
                "heal_dice": "1d6",
                "description": "Restores health.",
            },
            {
                "id": "guard",
                "name": "Guard",
                "action_type": "defend",
                "target_side": "self",
                "ac_bonus": 2,
                "description": "Raises defenses.",
            },
        ],
    )
    _write_json(
        tmp_path / "classes.json",
        [
            {
                "id": "fighter",
                "name": "Fighter",
                "sprite_id": "class_fighter",
                "playable": True,
                "hit_die": 10,
                "base_ac": 16,
                "base_abilities": {
                    "STR": 15,
                    "DEX": 12,
                    "CON": 14,
                    "INT": 8,
                    "WIS": 10,
                    "CHA": 10,
                },
                "proficient_abilities": ["STR", "CON"],
                "action_ids": ["slash", "guard"],
                "description": "Frontline warrior.",
            }
        ],
    )
    _write_json(
        tmp_path / "enemies.json",
        [
            {
                "id": "goblin",
                "name": "Goblin",
                "sprite_id": "enemy_goblin",
                "max_hp": 7,
                "ac": 14,
                "abilities": {
                    "STR": 8,
                    "DEX": 14,
                    "CON": 10,
                    "INT": 10,
                    "WIS": 8,
                    "CHA": 8,
                },
                "attack_bonus": 4,
                "action_ids": ["slash"],
                "cr": 0.25,
                "description": "A sneaky goblin.",
            }
        ],
    )
    _write_json(
        tmp_path / "encounters.json",
        [
            {
                "id": "ambush",
                "name": "Goblin Ambush",
                "min_enemies": 1,
                "max_enemies": 2,
                "entries": [
                    {
                        "enemy_id": "goblin",
                        "min_count": 1,
                        "max_count": 2,
                        "weight": 1,
                    }
                ],
                "description": "A small group of goblins.",
            }
        ],
    )
    _write_json(
        tmp_path / "companions.json",
        [
            {
                "id": "comp_fighter",
                "name": "Aldric",
                "race_id": "human",
                "class_id": "fighter",
                "sprite_id": "class_fighter",
                "abilities": {
                    "STR": 15,
                    "DEX": 12,
                    "CON": 14,
                    "INT": 8,
                    "WIS": 10,
                    "CHA": 10,
                },
                "bio": "A steady veteran blade.",
                "tavern_greeting": "Ready for the next contract.",
            }
        ],
    )
    _write_json(
        tmp_path / "events.json",
        {
            "journey_order": ["intro_event"],
            "events": [
                {
                    "id": "intro_event",
                    "title": "Roadside Encounter",
                    "entry_node_id": "start",
                    "nodes": [
                        {
                            "id": "start",
                            "title": "The Road",
                            "art_id": "forest_road",
                            "text": "A lone goblin watches from the brush.",
                            "choices": [
                                {
                                    "id": "parley",
                                    "label": "Parley",
                                    "check": {
                                        "ability": "CHA",
                                        "dc": 10,
                                        "advantage_classes": ["fighter"],
                                        "advantage_races": ["human"],
                                        "success": {
                                            "next_node_id": "done",
                                            "outcome_text": "The goblin waves you through.",
                                            "effects": {"set_flags": ["goblin_friend"]},
                                        },
                                        "failure": {
                                            "next_node_id": None,
                                            "outcome_text": "The goblin attacks!",
                                            "trigger_combat_pool_id": "ambush",
                                            "on_victory_node_id": "done",
                                        },
                                    },
                                }
                            ],
                        },
                        {
                            "id": "done",
                            "title": "Clear Road",
                            "art_id": "forest_road",
                            "text": "The path ahead is clear.",
                            "is_terminal": True,
                            "choices": [],
                        },
                    ],
                }
            ],
        },
    )
    return tmp_path


class TestRealGameData:
    def test_loads_real_starter_registries(self) -> None:
        data = load_game_data(REAL_DATA_DIR)

        assert isinstance(data, GameData)
        assert set(data.races.keys()) == {
            "human",
            "high_elf",
            "wood_elf",
            "drow",
            "half_elf",
            "hill_dwarf",
            "mountain_dwarf",
            "lightfoot_halfling",
            "strongheart_halfling",
            "asmodeus_tiefling",
            "zariel_tiefling",
            "forest_gnome",
            "rock_gnome",
            "dragonborn",
            "half_orc",
            "githyanki",
        }
        assert data.races["hill_dwarf"].hp_bonus == 1
        assert set(data.classes.keys()) == {
            "barbarian",
            "bard",
            "cleric",
            "druid",
            "fighter",
            "monk",
            "paladin",
            "ranger",
            "rogue",
            "sorcerer",
            "warlock",
            "wizard",
        }
        assert len(data.companions) == 12
        assert {c.class_id for c in data.companions.values()} == set(data.classes.keys())
        assert {"goblin", "skeleton", "orc", "bandit", "giant_rat"}.issubset(
            data.enemies.keys()
        )
        assert len(data.actions) >= 12
        assert len(data.encounters) >= 1
        assert data.encounters["goblin_ambush"].surrender_enemy_id == "goblin"
        assert data.journey_order == (
            "tavern_rumors",
            "forest_crossroads",
            "wayside_shrine",
            "cavern_gate",
        )
        assert set(data.journey_order).issubset(data.events.keys())

    def test_starter_entities_have_sprite_ids_and_valid_actions(self) -> None:
        data = load_game_data(REAL_DATA_DIR)

        for char_class in data.classes.values():
            assert char_class.sprite_id
            assert len(char_class.action_ids) >= 2
            for action_id in char_class.action_ids:
                assert action_id in data.actions

        for enemy in data.enemies.values():
            assert enemy.sprite_id
            assert enemy.max_hp > 0
            assert len(enemy.action_ids) >= 1
            for action_id in enemy.action_ids:
                assert action_id in data.actions

        assert data.actions["magic_missile"].auto_hit is True
        assert data.actions["magic_missile"].action_type is ActionType.ATTACK
        assert data.actions["cure_wounds"].action_type is ActionType.HEAL
        assert data.actions["cure_wounds"].target_side is TargetSide.ALLY


class TestLoaderValidation:
    def test_loads_valid_minimal_directory(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        data = load_game_data(data_dir)

        assert data.races["human"].ability_bonuses[Ability.STR] == 1
        assert data.actions["slash"].damage_dice == "1d8"
        assert data.classes["fighter"].hit_die == 10
        assert data.enemies["goblin"].attack_bonus == 4
        assert data.encounters["ambush"].entries[0].enemy_id == "goblin"

    @pytest.mark.parametrize("bad_value", ["yes", 1, None])
    def test_playable_flag_must_be_boolean(self, tmp_path: Path, bad_value: object) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        path = data_dir / "classes.json"
        classes = json.loads(path.read_text(encoding="utf-8"))
        classes[0]["playable"] = bad_value
        _write_json(path, classes)

        with pytest.raises(ValueError, match="playable"):
            load_game_data(data_dir)

    def test_only_the_four_core_classes_are_playable(self) -> None:
        data = load_game_data(REAL_DATA_DIR)

        assert {c.id for c in data.classes.values() if c.playable} == {
            "fighter",
            "rogue",
            "wizard",
            "cleric",
        }

    def test_missing_file_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        (data_dir / "enemies.json").unlink()

        with pytest.raises(ValueError, match="enemies.json"):
            load_game_data(data_dir)

    def test_duplicate_id_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        races = json.loads((data_dir / "races.json").read_text(encoding="utf-8"))
        races.append(dict(races[0]))
        _write_json(data_dir / "races.json", races)

        with pytest.raises(ValueError, match="Duplicate"):
            load_game_data(data_dir)

    def test_invalid_dice_expression_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        actions = json.loads((data_dir / "actions.json").read_text(encoding="utf-8"))
        actions[0]["damage_dice"] = "bad_dice"
        _write_json(data_dir / "actions.json", actions)

        with pytest.raises(ValueError, match="damage_dice|dice"):
            load_game_data(data_dir)

    def test_missing_required_field_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        enemies = json.loads((data_dir / "enemies.json").read_text(encoding="utf-8"))
        del enemies[0]["max_hp"]
        _write_json(data_dir / "enemies.json", enemies)

        with pytest.raises(ValueError, match="max_hp"):
            load_game_data(data_dir)

    def test_class_unknown_action_reference_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        classes = json.loads((data_dir / "classes.json").read_text(encoding="utf-8"))
        classes[0]["action_ids"].append("nonexistent_action")
        _write_json(data_dir / "classes.json", classes)

        with pytest.raises(ValueError, match="nonexistent_action"):
            load_game_data(data_dir)

    def test_enemy_unknown_action_reference_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        enemies = json.loads((data_dir / "enemies.json").read_text(encoding="utf-8"))
        enemies[0]["action_ids"] = ["ghost_attack"]
        _write_json(data_dir / "enemies.json", enemies)

        with pytest.raises(ValueError, match="ghost_attack"):
            load_game_data(data_dir)

    def test_encounter_unknown_enemy_reference_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        encounters = json.loads((data_dir / "encounters.json").read_text(encoding="utf-8"))
        encounters[0]["entries"][0]["enemy_id"] = "dragon"
        _write_json(data_dir / "encounters.json", encounters)

        with pytest.raises(ValueError, match="dragon"):
            load_game_data(data_dir)

    def test_race_negative_hp_bonus_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        races = json.loads((data_dir / "races.json").read_text(encoding="utf-8"))
        races[0]["hp_bonus"] = -1
        _write_json(data_dir / "races.json", races)

        with pytest.raises(ValueError, match="hp_bonus"):
            load_game_data(data_dir)

    def test_companion_unknown_race_or_class_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        companions = json.loads((data_dir / "companions.json").read_text(encoding="utf-8"))
        companions[0]["race_id"] = "centaur"
        _write_json(data_dir / "companions.json", companions)

        with pytest.raises(ValueError, match="centaur"):
            load_game_data(data_dir)

        sub_dir = tmp_path / "sub"
        sub_dir.mkdir()
        data_dir2 = _create_valid_data_dir(sub_dir)
        companions2 = json.loads((data_dir2 / "companions.json").read_text(encoding="utf-8"))
        companions2[0]["class_id"] = "artificer"
        _write_json(data_dir2 / "companions.json", companions2)

        with pytest.raises(ValueError, match="artificer"):
            load_game_data(data_dir2)

    def test_companion_duplicate_id_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        companions = json.loads((data_dir / "companions.json").read_text(encoding="utf-8"))
        companions.append(dict(companions[0]))
        _write_json(data_dir / "companions.json", companions)

        with pytest.raises(ValueError, match="Duplicate"):
            load_game_data(data_dir)

    def test_encounter_invalid_surrender_enemy_id_raises_value_error(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        encounters = json.loads((data_dir / "encounters.json").read_text(encoding="utf-8"))
        encounters[0]["surrender_enemy_id"] = "troll"
        _write_json(data_dir / "encounters.json", encounters)

        with pytest.raises(ValueError, match="troll"):
            load_game_data(data_dir)

    def test_events_invalid_journey_order_or_node_reference_raises_value_error(
        self, tmp_path: Path
    ) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))
        events["journey_order"] = ["missing_event"]
        _write_json(data_dir / "events.json", events)

        with pytest.raises(ValueError, match="missing_event"):
            load_game_data(data_dir)

        sub = tmp_path / "bad_node"
        sub.mkdir()
        data_dir2 = _create_valid_data_dir(sub)
        events2 = json.loads((data_dir2 / "events.json").read_text(encoding="utf-8"))
        events2["events"][0]["nodes"][0]["choices"][0]["check"]["success"]["next_node_id"] = (
            "ghost_node"
        )
        _write_json(data_dir2 / "events.json", events2)

        with pytest.raises(ValueError, match="ghost_node"):
            load_game_data(data_dir2)

    def test_events_choice_requires_exactly_one_of_check_or_outcome(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))
        events["events"][0]["nodes"][0]["choices"][0]["outcome"] = {
            "next_node_id": "done",
            "outcome_text": "Both set.",
        }
        _write_json(data_dir / "events.json", events)

        with pytest.raises(ValueError, match="exactly one"):
            load_game_data(data_dir)

    def test_events_invalid_combat_pool_or_class_or_dc_raises_value_error(
        self, tmp_path: Path
    ) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))
        events["events"][0]["nodes"][0]["choices"][0]["check"]["failure"][
            "trigger_combat_pool_id"
        ] = "missing_pool"
        _write_json(data_dir / "events.json", events)

        with pytest.raises(ValueError, match="missing_pool"):
            load_game_data(data_dir)

        sub = tmp_path / "bad_cls"
        sub.mkdir()
        data_dir2 = _create_valid_data_dir(sub)
        events2 = json.loads((data_dir2 / "events.json").read_text(encoding="utf-8"))
        events2["events"][0]["nodes"][0]["choices"][0]["check"]["advantage_classes"] = ["ninja"]
        _write_json(data_dir2 / "events.json", events2)

        with pytest.raises(ValueError, match="ninja"):
            load_game_data(data_dir2)

        sub2 = tmp_path / "bad_dc"
        sub2.mkdir()
        data_dir3 = _create_valid_data_dir(sub2)
        events3 = json.loads((data_dir3 / "events.json").read_text(encoding="utf-8"))
        events3["events"][0]["nodes"][0]["choices"][0]["check"]["dc"] = 0
        _write_json(data_dir3 / "events.json", events3)

        with pytest.raises(ValueError, match="dc"):
            load_game_data(data_dir3)


class TestNodeBackdrop:
    def test_backdrop_defaults_to_false_and_is_read(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))
        nodes = events["events"][0]["nodes"]
        nodes[0]["backdrop"] = True
        _write_json(data_dir / "events.json", events)

        loaded = load_game_data(data_dir).events[events["events"][0]["id"]].nodes

        assert loaded[nodes[0]["id"]].backdrop is True
        assert loaded[nodes[1]["id"]].backdrop is False

    def test_backdrop_must_be_a_boolean(self, tmp_path: Path) -> None:
        data_dir = _create_valid_data_dir(tmp_path)
        events = json.loads((data_dir / "events.json").read_text(encoding="utf-8"))
        events["events"][0]["nodes"][0]["backdrop"] = "yes"
        _write_json(data_dir / "events.json", events)

        with pytest.raises(ValueError, match="backdrop"):
            load_game_data(data_dir)


def test_data_loader_modules_do_not_import_pygame() -> None:
    loader_dir = REPO_ROOT / "src" / "fenrigaard" / "data_loader"
    py_files = list(loader_dir.glob("*.py"))
    assert py_files, "Expected Python modules under src/fenrigaard/data_loader/"

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("pygame"), (
                        f"Forbidden pygame import in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("pygame"), (
                    f"Forbidden pygame import in {py_file}"
                )
