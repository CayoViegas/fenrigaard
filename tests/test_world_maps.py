"""Content tests for the shipped world maps: links, reachability, and journey order."""

from __future__ import annotations

from pathlib import Path

import pytest

from fenrigaard.core.exploration import EventRequest, ExitRequest, MessageRequest
from fenrigaard.core.grid import Position
from fenrigaard.core.maps import MapData
from fenrigaard.core.pathfinding import chebyshev, find_path
from fenrigaard.core.world import WorldState
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
WORLD = ("tavern", "forest", "cavern_entrance")
# How far triggers and patrols stay from where an exit drops the leader.
_ARRIVAL_CLEARANCE = 3


def _maps() -> dict[str, MapData]:
    """A fresh load, so tests may block tiles."""
    data = load_game_data(DATA_DIR)
    return load_maps(DATA_DIR, data.events, data)


def _entries(maps: dict[str, MapData], map_id: str) -> list[Position]:
    """Every tile the leader can appear on: exit arrivals, plus the spawn of the start map."""
    arrivals = [
        exit_def.target_position
        for source in WORLD
        for exit_def in maps[source].exits
        if exit_def.target_map == map_id
    ]
    return ([maps[map_id].spawn] if map_id == "tavern" else []) + arrivals


def _block(data: MapData, tiles: list[Position]) -> None:
    for tile in tiles:
        data.grid.tile(tile).is_walkable = False


def _reachable(data: MapData, start: Position, goal: Position) -> bool:
    return start == goal or bool(find_path(data.grid, start, goal))


def _neighbors(position: Position) -> list[Position]:
    x, y = position
    return [(x + dx, y + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]


def _event_tiles(data: MapData, event_id: str) -> list[Position]:
    return [t.position for t in data.triggers if t.event and t.event.event_id == event_id]


@pytest.mark.parametrize("map_id", WORLD)
def test_exits_triggers_and_npcs_are_reachable(map_id: str) -> None:
    maps = _maps()
    data = maps[map_id]
    _block(data, [npc.position for npc in data.npcs])
    targets = [*(e.position for e in data.exits), *(t.position for t in data.triggers)]
    entries = _entries(maps, map_id)

    assert entries and data.exits
    for entry in entries:
        for target in targets:
            assert _reachable(data, entry, target), (entry, target)
        for npc in data.npcs:
            assert any(_reachable(data, entry, tile) for tile in _neighbors(npc.position)), npc.id


@pytest.mark.parametrize("map_id", WORLD)
def test_arrivals_are_clear_of_triggers_and_patrols(map_id: str) -> None:
    maps = _maps()
    data = maps[map_id]
    hazards = [
        *(t.position for t in data.triggers),
        *(tile for npc in data.npcs if npc.waypoints for tile in (npc.position, *npc.waypoints)),
    ]

    for arrival in _entries(maps, map_id):
        assert all(chebyshev(arrival, h) >= _ARRIVAL_CLEARANCE for h in hazards), arrival
        assert arrival not in [e.position for e in data.exits]


def test_every_journey_event_is_placed_with_its_speakers() -> None:
    maps = _maps()
    journey = load_game_data(DATA_DIR).journey_order
    where = {"tavern_rumors": "tavern", "cavern_gate": "cavern_entrance"}

    for event_id in journey:
        data = maps[where.get(event_id, "forest")]
        sources = [s.event for s in (*data.npcs, *data.triggers) if s.event]
        assert event_id in [ref.event_id for ref in sources], event_id

    innkeeper = next(n for n in maps["tavern"].npcs if n.service == "long_rest")
    assert innkeeper.event and innkeeper.event.event_id == "tavern_rumors"
    assert any(n.service == "training" for n in maps["tavern"].npcs)
    for data in maps.values():
        for npc in data.npcs:
            if npc.event and npc.event.event_id != "tavern_rumors":
                assert npc.hide_after_event == npc.event.event_id, npc.id
        assert not any(t.event and t.message for t in data.triggers)


@pytest.mark.parametrize("event_id", ["forest_crossroads", "wayside_shrine"])
def test_forest_stages_cannot_be_walked_around(event_id: str) -> None:
    maps = _maps()
    forest = maps["forest"]
    start = maps["tavern"].exits[0].target_position
    cavern_door = next(e for e in forest.exits if e.target_map == "cavern_entrance")
    later = [cavern_door.position]
    if event_id == "forest_crossroads":
        later += _event_tiles(forest, "wayside_shrine")

    _block(forest, _event_tiles(forest, event_id))

    for goal in later:
        assert not _reachable(forest, start, goal), goal


def test_cavern_gate_cannot_be_walked_through_unnoticed() -> None:
    maps = _maps()
    cavern = maps["cavern_entrance"]
    start = maps["forest"].exits[1].target_position
    inside = (cavern.grid.width - 3, start[1])
    assert _reachable(cavern, start, inside)

    _block(cavern, _event_tiles(cavern, "cavern_gate"))

    assert not _reachable(cavern, start, inside)


def test_exits_are_locked_in_journey_order() -> None:
    maps = _maps()
    locks = {
        (map_id, e.target_map): e.required_events for map_id in WORLD for e in maps[map_id].exits
    }

    assert locks == {
        ("tavern", "forest"): ("tavern_rumors",),
        ("forest", "tavern"): (),
        ("forest", "cavern_entrance"): ("forest_crossroads", "wayside_shrine"),
        ("cavern_entrance", "forest"): (),
    }


def _walk_to(world: WorldState, goal: Position) -> list[object]:
    """Walk until the goal or the first request; return the requests."""
    for _ in range(200):
        route = world.current.path_to(goal)
        assert route, (world.current_map_id, goal)
        result = world.current.try_step(route[0])
        if result.requests or world.current.leader_position == goal:
            return list(result.requests)
    raise AssertionError("never arrived")


def test_the_whole_journey_can_be_walked() -> None:
    world = WorldState(_maps(), "tavern")

    def exit_to(target: str):
        return next(e for e in world.current_map.exits if e.target_map == target)

    door = exit_to("forest")
    assert _walk_to(world, door.position) == [ExitRequest(door.id)]
    assert isinstance(world.use_exit(door.id, set()), MessageRequest)
    world.resolve_event("tavern_rumors")
    assert world.use_exit(door.id, set()) is None

    pass_door = exit_to("cavern_entrance")
    for event_id in ("forest_crossroads", "wayside_shrine"):
        [request] = _walk_to(world, pass_door.position)
        assert isinstance(request, EventRequest) and request.event_id == event_id
        world.resolve_event(event_id)
    assert not world.current.npc_positions
    assert _walk_to(world, pass_door.position) == [ExitRequest(pass_door.id)]
    assert world.use_exit(pass_door.id, set()) is None

    gate = _event_tiles(world.current_map, "cavern_gate")[0]
    [request] = _walk_to(world, gate)
    assert isinstance(request, EventRequest) and request.event_id == "cavern_gate"
    world.resolve_event("cavern_gate")
    assert not world.current.npc_positions
