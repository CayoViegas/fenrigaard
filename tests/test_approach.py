"""Tests for hostile NPCs noticing the leader and walking up to them."""

import json
from pathlib import Path

import pytest

from fenrigaard.core.exploration import EventRequest, ExplorationState
from fenrigaard.core.grid import GridMap, Position, Tile
from fenrigaard.core.maps import EventRef, MapData, NpcDef
from fenrigaard.core.pathfinding import chebyshev
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def make_state(
    *rows: str,
    npc_at: Position,
    radius: int = 3,
    resolved: set[str] | None = None,
) -> ExplorationState:
    grid = GridMap([[Tile(is_walkable=symbol != "#") for symbol in row] for row in rows])
    foe = NpcDef(
        id="foe",
        name="Foe",
        sprite_id="goblin",
        position=npc_at,
        waypoints=(),
        message="Halt!",
        event=EventRef("ambush", "start"),
        aggro_radius=radius,
    )
    map_data = MapData(id="m", name="M", grid=grid, spawn=(0, 0), npcs=(foe,), triggers=())
    return ExplorationState(map_data, resolved)


def test_foe_walks_up_to_a_leader_who_comes_close():
    state = make_state("......", npc_at=(4, 0))

    result = state.try_step((1, 0))

    assert [move.end for move in result.approach] == [(3, 0), (2, 0)]
    assert state.npc_positions["foe"] == (2, 0)
    assert result.requests == (EventRequest("ambush", "start", "foe", "Foe"),)


def test_foe_ignores_a_distant_leader():
    state = make_state("..........", npc_at=(8, 0))

    result = state.try_step((1, 0))

    assert result.approach == () and result.requests == ()
    assert state.npc_positions["foe"] == (8, 0)


@pytest.mark.parametrize("radius, resolved", [(0, None), (3, {"ambush"})])
def test_no_approach_without_a_radius_or_after_the_event(radius, resolved):
    state = make_state("......", npc_at=(3, 0), radius=radius, resolved=resolved)

    assert state.try_step((1, 0)).requests == ()


def test_a_foe_behind_a_long_wall_does_not_notice():
    state = make_state(
        "..........",
        "#########.",
        "..........",
        npc_at=(1, 2),
    )

    assert state.try_step((1, 0)).requests == ()


@pytest.mark.parametrize(
    "map_id, start, goal, event_id",
    [
        ("forest", (2, 8), (12, 8), "forest_crossroads"),
        ("cavern_entrance", (2, 7), (16, 7), "cavern_gate"),
    ],
)
def test_shipped_foes_approach_before_the_chokepoint(map_id, start, goal, event_id):
    game_data = load_game_data(DATA_DIR)
    maps = load_maps(DATA_DIR, game_data.events, game_data)
    state = ExplorationState(maps[map_id])
    assert state.leader_position == start

    for tile in state.path_to(goal):
        result = state.try_step(tile)
        if result.requests:
            break

    (request,) = result.requests
    assert request.event_id == event_id
    assert request.source_id in state.npc_positions  # an NPC, not the fallback trigger
    assert chebyshev(state.leader_position, state.npc_positions[request.source_id]) == 1
    assert state.leader_position != goal


def test_loader_rejects_a_radius_without_an_event(tmp_path: Path):
    for path in DATA_DIR.rglob("*.json"):
        target = tmp_path / path.relative_to(DATA_DIR)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    tavern = tmp_path / "maps" / "tavern.json"
    raw = json.loads(tavern.read_text(encoding="utf-8"))
    del raw["npcs"][0]["event"]
    raw["npcs"][0]["aggro_radius"] = 3
    tavern.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="aggro_radius"):
        load_maps(tmp_path, load_game_data(tmp_path).events)
