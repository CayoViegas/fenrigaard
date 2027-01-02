"""Tests for action range/cost, map encounters, participants, and the shipped fight data."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fenrigaard.core.maps import Behavior, EncounterDef, EnemyPlacement, ParticipantDef
from fenrigaard.core.models import ActionCost, GameData
from fenrigaard.core.pathfinding import find_path
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A writable copy of the shipped data."""
    return Path(shutil.copytree(DATA_DIR, tmp_path / "data"))


def _load(data_dir: Path):
    game = load_game_data(data_dir)
    return load_maps(data_dir, game.events, game)


# --- Actions ------------------------------------------------------------------


def test_shipped_actions_declare_range_and_cost() -> None:
    actions = load_game_data(DATA_DIR).actions

    ranges = {
        "longsword_strike": 1,
        "dagger_stab": 1,
        "mace_smite": 1,
        "scimitar_slash": 1,
        "greataxe_cleave": 1,
        "club_smash": 1,
        "fire_bolt": 24,
        "magic_missile": 24,
        "sacred_flame": 12,
        "cure_wounds": 1,
        "second_wind": 0,
    }
    assert {key: actions[key].range for key in ranges} == ranges
    bonus = {key for key, action in actions.items() if action.cost is ActionCost.BONUS}
    assert bonus == {"second_wind"}


@pytest.mark.parametrize(
    ("action_id", "key", "value", "message"),
    [
        ("longsword_strike", "range", None, "range"),
        ("longsword_strike", "range", 0, "range"),
        ("longsword_strike", "range", True, "range"),
        ("second_wind", "range", -1, "range"),
        ("longsword_strike", "cost", None, "cost"),
        ("longsword_strike", "cost", "free", "cost"),
    ],
)
def test_rejects_invalid_action_data(
    data_dir: Path, action_id: str, key: str, value: Any, message: str
) -> None:
    actions = _read(data_dir / "actions.json")
    entry = next(a for a in actions if a["id"] == action_id)
    if value is None:
        del entry[key]
    else:
        entry[key] = value
    _write(data_dir / "actions.json", actions)

    with pytest.raises(ValueError, match=message):
        load_game_data(data_dir)


# --- Map encounters -----------------------------------------------------------


def _forest_mutation(data_dir: Path, mutate: Callable[[dict[str, Any]], None]) -> None:
    path = data_dir / "maps" / "forest.json"
    raw = _read(path)
    mutate(raw)
    _write(path, raw)


def _enemy(raw: dict[str, Any], index: int) -> dict[str, Any]:
    return raw["encounters"][0]["enemies"][index]


def _ally(raw: dict[str, Any]) -> dict[str, Any]:
    return raw["encounters"][0]["participants"][0]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda m: m.update(encounters={}), "encounters"),
        (lambda m: m["encounters"].append(dict(m["encounters"][0])), "Duplicate"),
        (lambda m: m["encounters"][0].update(id="nope"), "Unknown encounter 'nope'"),
        (lambda m: m["encounters"][0].update(enemies=[]), "enemies"),
        (lambda m: _enemy(m, 0).update(enemy_id="nope"), "Unknown enemy id 'nope'"),
        (lambda m: _enemy(m, 0).update(npc="nope"), "Unknown npc 'nope'"),
        (lambda m: _enemy(m, 0).pop("npc"), "exactly one of 'npc' or 'position'"),
        (lambda m: _enemy(m, 0).update(position=[9, 5]), "exactly one of 'npc' or 'position'"),
        (lambda m: _enemy(m, 1).update(npc="goblin_lookout"), "twice"),
        (lambda m: _enemy(m, 2).update(position=[0, 0]), "walkable"),
        (lambda m: _enemy(m, 2).update(position=[99, 0]), "outside"),
        (lambda m: _enemy(m, 2).update(position=[10, 7]), "overlap"),
        (lambda m: _enemy(m, 2).update(position=[2, 8]), "overlap"),
        (lambda m: _ally(m).update(position=_enemy(m, 2)["position"]), "overlap"),
        (lambda m: _ally(m).update(creature_id="nope"), "Unknown creature id 'nope'"),
        (lambda m: _ally(m).update(behavior="defender"), "behavior"),
        (lambda m: _ally(m).pop("required_flag"), "required_flag"),
        (lambda m: _ally(m).update(behavior="coward"), "required_flag"),
        (
            lambda m: m["encounters"][0]["participants"].append(
                {**_ally(m), "position": [6, 10]}
            ),
            "twice",
        ),
        (lambda m: m["npcs"][0].update(immortal="yes"), "immortal"),
    ],
)
def test_rejects_invalid_encounters(
    data_dir: Path, mutate: Callable[[dict[str, Any]], Any], message: str
) -> None:
    _forest_mutation(data_dir, mutate)

    with pytest.raises(ValueError, match=message):
        _load(data_dir)


def test_rejects_event_combat_without_an_encounter_on_the_map(data_dir: Path) -> None:
    _forest_mutation(data_dir, lambda m: m.pop("encounters"))

    with pytest.raises(ValueError, match="no encounter 'goblin_ambush'"):
        _load(data_dir)


def test_rejects_encounters_without_game_data() -> None:
    with pytest.raises(ValueError, match="Unknown"):
        load_maps(DATA_DIR, load_game_data(DATA_DIR).events)


def test_parses_npcs_participants_and_immortal_flag(data_dir: Path) -> None:
    def mutate(raw: dict[str, Any]) -> None:
        raw["npcs"].append(
            {
                "id": "peddler",
                "name": "Peddler",
                "sprite_id": "merchant",
                "position": [4, 5],
                "waypoints": [],
                "message": "Oh no.",
                "immortal": True,
            }
        )
        raw["encounters"][0]["participants"].append(
            {"npc": "peddler", "creature_id": "merchant", "behavior": "coward"}
        )

    _forest_mutation(data_dir, mutate)

    forest = _load(data_dir)["forest"]

    npcs = {npc.id: npc for npc in forest.npcs}
    assert npcs["peddler"].immortal and not npcs["goblin_lookout"].immortal
    coward = forest.encounters[0].participants[-1]
    assert coward == ParticipantDef("peddler", "merchant", Behavior.COWARD, npc_id="peddler")


# --- Shipped fights -----------------------------------------------------------


def _shipped() -> tuple[GameData, dict[str, EncounterDef], dict]:
    game = load_game_data(DATA_DIR)
    maps = load_maps(DATA_DIR, game.events, game)
    fights = {e.id: e for data in maps.values() for e in data.encounters}
    return game, fights, maps


def test_shipped_maps_declare_the_three_fights() -> None:
    game, fights, maps = _shipped()

    assert {key: len(value.enemies) for key, value in fights.items()} == {
        "goblin_ambush": 3,
        "raider_warband": 3,
        "training_drill": 2,
    }
    assert [e.id for e in maps["practice"].encounters] == ["training_drill"]
    crossroads = fights["goblin_ambush"]
    surrender = game.encounters["goblin_ambush"].surrender_enemy_id
    assert surrender in [enemy.enemy_id for enemy in crossroads.enemies]
    assert crossroads.enemies[0] == EnemyPlacement("goblin", npc_id="goblin_lookout")


def test_merchant_helps_at_the_crossroads_once_recruited() -> None:
    game, fights, _ = _shipped()

    [merchant] = fights["goblin_ambush"].participants
    assert (merchant.id, merchant.behavior, merchant.required_flag) == (
        "merchant",
        Behavior.HELPER,
        "merchant_recruited",
    )
    assert merchant.position is not None
    assert game.allies[merchant.creature_id].max_hp > 0


def test_fixed_enemy_tiles_are_reachable_from_the_spawn() -> None:
    _, _, maps = _shipped()

    for data in maps.values():
        for encounter in data.encounters:
            for member in (*encounter.enemies, *encounter.participants):
                if member.position is not None:
                    assert find_path(data.grid, data.spawn, member.position), encounter.id


def test_rejects_a_surrender_enemy_missing_from_the_fight(data_dir: Path) -> None:
    def mutate(raw: dict[str, Any]) -> None:
        for enemy in raw["encounters"][0]["enemies"]:
            enemy["enemy_id"] = "bandit"

    _forest_mutation(data_dir, mutate)

    with pytest.raises(ValueError, match="surrender"):
        _load(data_dir)
