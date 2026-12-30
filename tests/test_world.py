"""Tests for the world state: travel through exits, persistence, and journey reset."""

from __future__ import annotations

import pytest

from fenrigaard.core.exploration import EventRequest, ExitRequest, MessageRequest
from fenrigaard.core.grid import GridMap, Position, Tile
from fenrigaard.core.maps import EventRef, ExitDef, MapData, NpcDef, TriggerDef
from fenrigaard.core.world import WorldState


def make_map(map_id: str, width: int = 5, **entities) -> MapData:
    grid = GridMap([[Tile() for _ in range(width)] for _ in range(2)])
    return MapData(
        id=map_id,
        name=map_id.title(),
        grid=grid,
        spawn=entities.pop("spawn", (0, 0)),
        npcs=entities.pop("npcs", ()),
        triggers=entities.pop("triggers", ()),
        exits=entities.pop("exits", ()),
    )


def make_npc(npc_id: str, position: Position, *waypoints: Position, **fields) -> NpcDef:
    return NpcDef(
        id=npc_id,
        name=npc_id.title(),
        sprite_id=npc_id,
        position=position,
        waypoints=waypoints,
        message="Hi.",
        **fields,
    )


def door(target_map: str, target_position: Position, **fields) -> ExitDef:
    return ExitDef(
        id="door",
        position=(1, 0),
        target_map=target_map,
        target_position=target_position,
        **fields,
    )


def make_world(home: MapData, away: MapData) -> WorldState:
    return WorldState({home.id: home, away.id: away}, home.id)


def test_starts_on_the_start_map_without_touching_the_map_data() -> None:
    home = make_map("home")
    world = make_world(home, make_map("away"))

    assert (world.current_map_id, world.current_map) == ("home", home)
    assert world.current.leader_position == (0, 0)
    assert world.resolved_events == frozenset()
    assert home.grid.tile((0, 0)).occupant is None


def test_unknown_start_map_is_rejected() -> None:
    with pytest.raises(ValueError, match="nowhere"):
        WorldState({"home": make_map("home")}, "nowhere")


def test_stepping_on_an_exit_requests_travel() -> None:
    world = make_world(make_map("home", exits=(door("away", (3, 1)),)), make_map("away"))

    result = world.current.try_step((1, 0))

    assert result.requests == (ExitRequest(source_id="door"),)
    assert world.use_exit("door", set()) is None
    assert world.current_map_id == "away"
    assert world.current.leader_position == (3, 1)


def test_exit_needs_the_leader_on_its_tile() -> None:
    world = make_world(make_map("home", exits=(door("away", (3, 1)),)), make_map("away"))

    with pytest.raises(ValueError, match="door"):
        world.use_exit("door", set())
    with pytest.raises(ValueError, match="window"):
        world.use_exit("window", set())


def test_locked_exit_returns_its_message_until_flag_and_events_are_met() -> None:
    exit_def = door(
        "away",
        (3, 1),
        required_flag="has_key",
        required_events=("first", "second"),
        locked_message="Barred.",
    )
    world = make_world(make_map("home", exits=(exit_def,)), make_map("away"))
    world.current.try_step((1, 0))
    locked = MessageRequest(speaker=None, text="Barred.", source_id="door")

    assert world.use_exit("door", set()) == locked
    world.resolve_event("first")
    world.resolve_event("second")
    assert world.use_exit("door", set()) == locked
    assert world.current_map_id == "home"

    assert world.use_exit("door", {"has_key"}) is None
    assert world.current_map_id == "away"


def test_locked_exit_needs_every_required_event() -> None:
    exit_def = door("away", (3, 1), required_events=("first", "second"), locked_message="No.")
    world = make_world(make_map("home", exits=(exit_def,)), make_map("away"))
    world.current.try_step((1, 0))
    world.resolve_event("first")

    assert world.use_exit("door", set()) is not None


def _round_trip_world() -> WorldState:
    back = ExitDef(id="back", position=(4, 0), target_map="home", target_position=(0, 0))
    home = make_map(
        "home",
        npcs=(make_npc("guard", (2, 1), (4, 1), (2, 1)),),
        triggers=(TriggerDef(id="sign", position=(0, 1), message="Sign.", once=True),),
        exits=(door("away", (3, 0)),),
    )
    return make_world(home, make_map("away", exits=(back,)))


def test_maps_keep_positions_patrols_and_fired_triggers() -> None:
    world = _round_trip_world()
    home = world.current
    home.try_step((0, 1))
    home.try_step((1, 0))
    positions = home.npc_positions
    world.use_exit("door", set())
    assert home.grid.tile((1, 0)).occupant is None

    world.current.try_step((4, 0))
    world.use_exit("back", set())

    assert world.current is home
    assert home.leader_position == (0, 0)
    assert home.npc_positions == positions
    assert home.fired_triggers == {"sign"}


def test_arrival_tile_taken_by_a_patrol_uses_the_nearest_free_one() -> None:
    back = ExitDef(id="back", position=(4, 0), target_map="home", target_position=(3, 1))
    home = make_map(
        "home",
        npcs=(make_npc("guard", (2, 1), (3, 1)),),
        exits=(door("away", (3, 0)),),
    )
    world = make_world(home, make_map("away", exits=(back,)))
    world.current.try_step((1, 0))  # The guard walks onto (3, 1) and stays there.
    world.use_exit("door", set())
    world.current.try_step((4, 0))
    world.use_exit("back", set())

    arrived = world.current.leader_position
    assert arrived != (3, 1)
    assert max(abs(arrived[0] - 3), abs(arrived[1] - 1)) == 1


def test_resolving_an_event_removes_its_npcs_and_frees_their_tiles() -> None:
    lurker = make_npc("lurker", (1, 0), hide_after_event="ambush")
    world = make_world(make_map("home", npcs=(lurker,)), make_map("away"))

    world.resolve_event("ambush")

    assert world.resolved_events == {"ambush"}
    assert world.current.npc_positions == {}
    assert world.current.interact() is None
    assert world.current.try_step((1, 0)).moved


def test_npcs_hidden_before_the_first_visit_never_appear() -> None:
    lurker = make_npc("lurker", (2, 0), hide_after_event="ambush")
    home = make_map("home", exits=(door("away", (0, 0)),))
    world = make_world(home, make_map("away", npcs=(lurker,)))
    world.resolve_event("ambush")
    world.current.try_step((1, 0))
    world.use_exit("door", set())

    assert world.current.npc_positions == {}


def test_reset_journey_restores_maps_and_events() -> None:
    ref = EventRef("ambush", "start")
    home = make_map("home", exits=(door("away", (0, 0)),))
    away = make_map(
        "away",
        npcs=(make_npc("lurker", (3, 0), hide_after_event="ambush"),),
        triggers=(TriggerDef(id="trap", position=(1, 0), once=True, event=ref),),
    )
    world = make_world(home, away)
    world.current.try_step((1, 0))
    world.use_exit("door", set())
    world.resolve_event("ambush")

    world.reset_journey()

    assert world.current_map_id == "home"
    assert world.current.leader_position == (0, 0)
    assert world.resolved_events == frozenset()

    world.current.try_step((1, 0))
    world.use_exit("door", set())
    assert world.current.npc_positions == {"lurker": (3, 0)}
    requests = world.current.try_step((1, 0)).requests
    assert [type(request) for request in requests] == [EventRequest]
