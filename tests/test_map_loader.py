"""Tests for the map and terrain loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from fenrigaard.core.grid import Cover, GridMap, Position
from fenrigaard.core.pathfinding import find_path
from fenrigaard.data_loader.map_loader import load_map

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _terrains() -> list[dict[str, Any]]:
    def terrain(terrain_id: str, **overrides: Any) -> dict[str, Any]:
        entry = {
            "id": terrain_id,
            "walkable": True,
            "movement_cost": 1,
            "blocks_vision": False,
            "cover": "none",
            "stairs": False,
        }
        return {**entry, **overrides}

    return [
        terrain("floor"),
        terrain("wall", walkable=False, blocks_vision=True, cover="full"),
        terrain("mud", movement_cost=2),
        terrain("stairs", stairs=True),
    ]


def _map() -> dict[str, Any]:
    return {
        "id": "room",
        "name": "Room",
        "legend": {"#": "wall", ".": "floor", "~": "mud", "S": "stairs"},
        "tiles": ["######", "#..~S#", "#....#", "######"],
        "elevation": ["000000", "000012", "000000", "000000"],
        "spawn": [1, 1],
        "npcs": [
            {
                "id": "guard",
                "name": "Guard",
                "sprite_id": "guard",
                "position": [2, 2],
                "waypoints": [[4, 2], [2, 2]],
                "message": "Halt.",
            }
        ],
        "triggers": [{"id": "sign", "position": [3, 2], "message": "A sign.", "once": True}],
    }


def _load(tmp_path: Path, map_raw: Any, terrains: Any = None, map_id: str = "room"):
    (tmp_path / "maps").mkdir(exist_ok=True)
    (tmp_path / "terrains.json").write_text(
        json.dumps(_terrains() if terrains is None else terrains), encoding="utf-8"
    )
    (tmp_path / "maps" / f"{map_id}.json").write_text(json.dumps(map_raw), encoding="utf-8")
    return load_map(tmp_path, map_id)


def test_loads_tiles_and_entities(tmp_path: Path) -> None:
    data = _load(tmp_path, _map())

    assert (data.id, data.name, data.spawn) == ("room", "Room", (1, 1))
    assert (data.grid.width, data.grid.height) == (6, 4)
    wall = data.grid.tile((0, 0))
    assert (wall.is_walkable, wall.blocks_vision, wall.cover) == (False, True, Cover.FULL)
    assert data.grid.tile((3, 1)).movement_cost == 2
    stairs = data.grid.tile((4, 1))
    assert (stairs.is_stairs, stairs.elevation) == (True, 1)

    guard = data.npcs[0]
    assert (guard.id, guard.name, guard.sprite_id, guard.message) == ("guard", "Guard", "guard", "Halt.")
    assert (guard.position, guard.waypoints) == ((2, 2), ((4, 2), (2, 2)))
    sign = data.triggers[0]
    assert (sign.id, sign.position, sign.message, sign.once) == ("sign", (3, 2), "A sign.", True)


def test_each_load_returns_a_fresh_unoccupied_grid(tmp_path: Path) -> None:
    first = _load(tmp_path, _map())
    assert all(
        first.grid.tile((x, y)).occupant is None
        for x in range(first.grid.width)
        for y in range(first.grid.height)
    )
    first.grid.place("someone", (1, 1))
    assert first.grid.tile((2, 1)).occupant is None

    second = load_map(tmp_path, "room")
    assert second.grid is not first.grid
    assert second.grid.tile((1, 1)).occupant is None


def _set(path: tuple[Any, ...], value: Any):
    def mutate(raw: dict[str, Any]) -> None:
        target: Any = raw
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _delete(key: str):
    def mutate(raw: dict[str, Any]) -> None:
        del raw[key]

    return mutate


def _duplicate(key: str, position: list[int]):
    def mutate(raw: dict[str, Any]) -> None:
        raw[key].append({**raw[key][0], "position": position})

    return mutate


def _second(key: str, new_id: str, position: list[int]):
    def mutate(raw: dict[str, Any]) -> None:
        raw[key].append({**raw[key][0], "id": new_id, "position": position})

    return mutate


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_delete("spawn"), "spawn"),
        (_delete("tiles"), "tiles"),
        (_set(("id",), "other"), "does not match"),
        (_set(("tiles",), []), "tiles"),
        (_set(("tiles", 1), "#..#"), "same length"),
        (_set(("tiles", 1), 7), "string"),
        (_set(("elevation", 1), "00001"), "same length"),
        (_set(("elevation",), ["000000"] * 3), "6x3"),
        (_set(("elevation",), ["00000"] * 4), "5x4"),
        (_set(("elevation", 1), "0000x0"), "digit"),
        (_set(("tiles", 1), "#..?S#"), "symbol"),
        (_set(("legend", "."), "lava"), "terrain"),
        (_set(("legend", ".."), "floor"), "one character"),
        (_set(("spawn",), [1]), "position"),
        (_set(("spawn",), [True, 1]), "position"),
        (_set(("spawn",), [9, 1]), "outside"),
        (_set(("spawn",), [-1, 1]), "outside"),
        (_set(("spawn",), [0, 0]), "walkable"),
        (_set(("npcs", 0, "position"), [6, 2]), "outside"),
        (_set(("npcs", 0, "position"), [0, 2]), "walkable"),
        (_set(("npcs", 0, "waypoints", 0), [4, 9]), "outside"),
        (_set(("npcs", 0, "waypoints", 0), [5, 2]), "walkable"),
        (_set(("npcs", 0, "waypoints"), "none"), "waypoints"),
        (_set(("npcs", 0, "message"), ""), "message"),
        (_set(("triggers", 0, "position"), [3, 9]), "outside"),
        (_set(("triggers", 0, "position"), [0, 1]), "walkable"),
        (_set(("triggers", 0, "once"), "yes"), "once"),
        (_set(("npcs", 0, "position"), [1, 1]), "overlap"),
        (_second("npcs", "other", [2, 2]), "overlap"),
        (_second("triggers", "other", [3, 2]), "overlap"),
        (_duplicate("npcs", [4, 2]), "Duplicate"),
        (_duplicate("triggers", [4, 2]), "Duplicate"),
    ],
)
def test_rejects_invalid_maps(tmp_path: Path, mutate, message: str) -> None:
    raw = _map()
    mutate(raw)

    with pytest.raises(ValueError, match=message):
        _load(tmp_path, raw)


@pytest.mark.parametrize(
    ("index", "key", "value", "message"),
    [
        (1, "id", "floor", "Duplicate"),
        (0, "walkable", 1, "walkable"),
        (0, "movement_cost", 0, "movement_cost"),
        (0, "cover", "some", "cover"),
    ],
)
def test_rejects_invalid_terrains(
    tmp_path: Path, index: int, key: str, value: Any, message: str
) -> None:
    terrains = _terrains()
    terrains[index][key] = value

    with pytest.raises(ValueError, match=message):
        _load(tmp_path, _map(), terrains)


def test_rejects_missing_and_malformed_files(tmp_path: Path) -> None:
    _load(tmp_path, _map())

    with pytest.raises(ValueError, match="Missing required data file"):
        load_map(tmp_path, "nowhere")

    (tmp_path / "maps" / "room.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_map(tmp_path, "room")

    with pytest.raises(ValueError, match="JSON object"):
        _load(tmp_path, [])


# --- Shipped test map ---------------------------------------------------------


def _reachable(grid: GridMap, start: Position, goal: Position) -> bool:
    return start == goal or bool(find_path(grid, start, goal))


def test_shipped_map_has_the_required_features() -> None:
    data = load_map(DATA_DIR, "test_grounds")
    tiles = [
        data.grid.tile((x, y)) for x in range(data.grid.width) for y in range(data.grid.height)
    ]

    assert (data.grid.width, data.grid.height) == (40, 24)
    assert any(not tile.is_walkable for tile in tiles)
    assert any(tile.movement_cost == 2 for tile in tiles)
    assert any(tile.is_stairs for tile in tiles)
    assert len({tile.elevation for tile in tiles if tile.is_walkable}) >= 3
    assert any(npc.waypoints for npc in data.npcs)
    assert any(trigger.once for trigger in data.triggers)


def test_shipped_map_entities_are_reachable() -> None:
    data = load_map(DATA_DIR, "test_grounds")

    for trigger in data.triggers:
        assert _reachable(data.grid, data.spawn, trigger.position), trigger.id
    for npc in data.npcs:
        assert _reachable(data.grid, data.spawn, npc.position), npc.id
        route = (npc.position, *npc.waypoints, *npc.waypoints[:1])
        for waypoint in npc.waypoints:
            assert _reachable(data.grid, data.spawn, waypoint), npc.id
        for start, goal in zip(route, route[1:]):
            assert _reachable(data.grid, start, goal), npc.id


def test_shipped_map_high_ground_needs_the_stairs() -> None:
    data = load_map(DATA_DIR, "test_grounds")
    high = [
        (x, y)
        for x in range(data.grid.width)
        for y in range(data.grid.height)
        if data.grid.tile((x, y)).elevation == 2 and data.grid.tile((x, y)).is_walkable
    ]
    assert high
    assert _reachable(data.grid, data.spawn, high[0])

    for x in range(data.grid.width):
        for y in range(data.grid.height):
            tile = data.grid.tile((x, y))
            if tile.is_stairs:
                tile.is_walkable = False
    assert not _reachable(data.grid, data.spawn, high[0])
