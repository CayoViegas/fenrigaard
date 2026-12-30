"""Tests for the exploration state: movement, patrols, triggers, and interaction."""

import pytest

from fenrigaard.core.exploration import (
    EventRequest,
    ExplorationState,
    MessageRequest,
    NpcMove,
    ServiceRequest,
)
from fenrigaard.core.grid import GridMap, Position, Tile
from fenrigaard.core.maps import EventRef, MapData, NpcDef, TriggerDef
from map_fixtures import load_fixture_map



def make_npc(npc_id: str, position: Position, *waypoints: Position) -> NpcDef:
    return NpcDef(
        id=npc_id,
        name=npc_id.title(),
        sprite_id=npc_id,
        position=position,
        waypoints=waypoints,
        message=f"Hello from {npc_id}.",
    )


def make_state(
    *rows: str,
    spawn: Position = (0, 0),
    npcs: tuple[NpcDef, ...] = (),
    triggers: tuple[TriggerDef, ...] = (),
) -> ExplorationState:
    """Build a state from rows of `.` floor and `#` wall."""
    grid = GridMap([[Tile(is_walkable=symbol != "#") for symbol in row] for row in rows])
    return ExplorationState(
        MapData(id="m", name="M", grid=grid, spawn=spawn, npcs=npcs, triggers=triggers)
    )


def walk(state: ExplorationState, *steps: Position) -> list:
    return [state.try_step(step) for step in steps]


def pace(state: ExplorationState, count: int) -> None:
    """Spend `count` ticks stepping back and forth between (0, 0) and (1, 0)."""
    for _ in range(count):
        x = 1 - state.leader_position[0]
        assert state.try_step((x, 0)).moved


def test_initial_state_places_leader_and_npcs():
    state = make_state("....", spawn=(1, 0), npcs=(make_npc("guard", (3, 0)),))

    assert state.leader_position == (1, 0)
    assert state.npc_positions == {"guard": (3, 0)}
    assert state.tick == 0
    assert state.grid.tile((1, 0)).occupant is not None
    assert state.grid.tile((3, 0)).occupant is not None


def test_successful_step_moves_leader_and_advances_tick():
    state = make_state("...", "...")

    result = state.try_step((1, 1))

    assert result.moved
    assert state.leader_position == (1, 1)
    assert state.tick == 1
    assert state.grid.tile((0, 0)).occupant is None
    assert state.grid.tile((1, 1)).occupant is not None


@pytest.mark.parametrize("target", [(1, 0), (2, 0), (0, 0), (-1, 0), (0, 1)])
def test_illegal_step_changes_nothing(target):
    # (1, 0) is a wall, (2, 0) is not adjacent, (0, 0) is the leader, (0, 1) holds an NPC.
    state = make_state(".#.", "...", npcs=(make_npc("guard", (0, 1), (2, 1)),))

    result = state.try_step(target)

    assert not result.moved
    assert result.npc_moves == () and result.requests == ()
    assert state.tick == 0
    assert state.leader_position == (0, 0)
    assert state.npc_positions == {"guard": (0, 1)}


def test_npc_id_matching_the_leader_occupant_does_not_collide():
    state = make_state("...", npcs=(make_npc("leader", (2, 0)),))

    assert state.grid.tile((0, 0)).occupant != state.grid.tile((2, 0)).occupant


def test_patrol_advances_one_step_per_tick_and_loops():
    state = make_state(
        "......",
        "......",
        npcs=(make_npc("guard", (2, 1), (4, 1), (2, 1)),),
    )

    seen = []
    for _ in range(6):
        pace(state, 1)
        seen.append(state.npc_positions["guard"])

    assert seen == [(3, 1), (4, 1), (3, 1), (2, 1), (3, 1), (4, 1)]


def test_step_result_reports_npc_moves():
    state = make_state("....", "....", npcs=(make_npc("guard", (1, 1), (3, 1)),))

    result = state.try_step((1, 0))

    assert result.npc_moves == (NpcMove("guard", (1, 1), (2, 1)),)


def test_patrol_with_one_waypoint_stops_there():
    state = make_state("....", "....", npcs=(make_npc("guard", (1, 1), (2, 1)),))

    pace(state, 4)

    assert state.npc_positions["guard"] == (2, 1)


def test_patrol_routes_around_walls():
    state = make_state(
        "......",
        "...#..",
        "......",
        spawn=(0, 0),
        npcs=(make_npc("guard", (2, 1), (4, 1)),),
    )

    pace(state, 4)  # No corner cutting, so the detour takes four orthogonal steps.

    assert state.npc_positions["guard"] == (4, 1)


def test_patrol_waits_for_the_leader_instead_of_detouring():
    state = make_state(
        ".....",
        ".....",
        spawn=(2, 0),
        npcs=(make_npc("guard", (0, 1), (4, 1)),),
    )

    result = state.try_step((1, 1))

    assert result.moved and result.npc_moves == ()
    assert state.npc_positions["guard"] == (0, 1)

    state.try_step((1, 0))

    assert state.npc_positions["guard"] == (1, 1)


def test_patrol_waits_for_another_npc():
    state = make_state(
        ".....",
        ".....",
        npcs=(make_npc("guard", (0, 1), (4, 1)), make_npc("post", (2, 1))),
    )

    pace(state, 3)

    assert state.npc_positions == {"guard": (1, 1), "post": (2, 1)}


def test_unreachable_waypoint_is_rejected():
    with pytest.raises(ValueError, match="guard"):
        make_state("..#.", npcs=(make_npc("guard", (1, 0), (3, 0)),))


def test_entering_a_trigger_returns_a_message():
    trigger = TriggerDef(id="sign", position=(1, 0), message="A sign.", once=False)
    state = make_state("...", triggers=(trigger,))

    first, away, again = walk(state, (1, 0), (2, 0), (1, 0))

    assert first.requests == (MessageRequest(speaker=None, text="A sign.", source_id="sign"),)
    assert away.requests == ()
    assert again.requests == first.requests


def test_one_shot_trigger_fires_once():
    trigger = TriggerDef(id="door", position=(1, 0), message="Door.", once=True)
    state = make_state("...", triggers=(trigger,))

    first, _, again = walk(state, (1, 0), (2, 0), (1, 0))

    assert [request.source_id for request in first.requests] == ["door"]
    assert again.requests == ()
    assert state.fired_triggers == {"door"}


def test_trigger_on_spawn_fires_only_when_entered_again():
    trigger = TriggerDef(id="start", position=(0, 0), message="Start.", once=True)
    state = make_state("..", triggers=(trigger,))

    assert state.fired_triggers == set()

    _, back = walk(state, (1, 0), (0, 0))

    assert [request.source_id for request in back.requests] == ["start"]


@pytest.mark.parametrize("npc_position", [(2, 1), (2, 2), (1, 2)])
def test_interact_with_adjacent_npc(npc_position):
    state = make_state(
        "...", "...", "...", spawn=(1, 1), npcs=(make_npc("guard", npc_position),)
    )
    expected = MessageRequest(speaker="Guard", text="Hello from guard.", source_id="guard")

    assert state.interact() == expected
    assert state.interact("guard") == expected
    assert state.tick == 0


def test_interact_out_of_range_returns_none():
    state = make_state("...", npcs=(make_npc("guard", (2, 0)),))

    assert state.interact() is None
    assert state.interact("guard") is None


def test_interact_picks_the_requested_or_the_orthogonal_npc():
    state = make_state(
        "..", "..", npcs=(make_npc("diagonal", (1, 1)), make_npc("side", (1, 0)))
    )

    assert state.interact().source_id == "side"
    assert state.interact("diagonal").source_id == "diagonal"


def test_path_to_uses_current_occupancy():
    state = make_state("...", "...", npcs=(make_npc("guard", (1, 0)),))

    assert state.path_to((2, 0)) == [(1, 1), (2, 0)]
    assert state.path_to((1, 0)) == []


def test_path_next_to_ends_adjacent_to_the_npc():
    state = make_state(".....", npcs=(make_npc("guard", (4, 0)),))

    assert state.path_next_to("guard") == [(1, 0), (2, 0), (3, 0)]


def test_path_next_to_is_empty_when_adjacent_or_unreachable():
    adjacent = make_state("..", ".#", npcs=(make_npc("guard", (1, 0)),))
    walled = make_state(".#.", npcs=(make_npc("guard", (2, 0)),))

    assert adjacent.path_next_to("guard") == []
    assert walled.path_next_to("guard") == []


def test_unknown_npc_id_raises():
    state = make_state("..")

    with pytest.raises(KeyError):
        state.path_next_to("ghost")
    with pytest.raises(KeyError):
        state.interact("ghost")


def _speaker(**fields) -> NpcDef:
    return NpcDef(
        id="martha",
        name="Martha",
        sprite_id="martha",
        position=(1, 0),
        waypoints=(),
        message="Welcome back.",
        **fields,
    )


def test_npc_event_comes_first_then_its_service() -> None:
    npc = _speaker(event=EventRef("rumors", "start"), service="long_rest")
    state = make_state("..", npcs=(npc,))

    assert state.interact() == EventRequest(
        event_id="rumors", node_id="start", source_id="martha", speaker="Martha"
    )

    state.resolved_events.add("rumors")

    assert state.interact() == ServiceRequest(
        service="long_rest", speaker="Martha", text="Welcome back.", source_id="martha"
    )


def test_npc_with_a_resolved_event_and_no_service_says_its_message() -> None:
    state = make_state("..", npcs=(_speaker(event=EventRef("rumors", "start")),))
    state.resolved_events.add("rumors")

    assert state.interact() == MessageRequest("Martha", "Welcome back.", "martha")


def test_event_trigger_fires_until_its_event_is_resolved() -> None:
    trigger = TriggerDef(id="trap", position=(1, 0), once=True, event=EventRef("ambush", "go"))
    state = make_state("...", triggers=(trigger,))
    expected = (EventRequest(event_id="ambush", node_id="go", source_id="trap", speaker=None),)

    first, _, again = walk(state, (1, 0), (2, 0), (1, 0))
    assert first.requests == again.requests == expected

    state.resolved_events.add("ambush")
    _, back = walk(state, (2, 0), (1, 0))
    assert back.requests == ()


def test_trigger_with_message_and_event_requests_both() -> None:
    trigger = TriggerDef(
        id="trap", position=(1, 0), once=True, message="Snap.", event=EventRef("ambush", "go")
    )
    state = make_state("..", triggers=(trigger,))

    requests = state.try_step((1, 0)).requests

    assert [type(request) for request in requests] == [MessageRequest, EventRequest]


def test_fixture_map_runs_its_patrol_and_triggers():
    state = ExplorationState(load_fixture_map("test_grounds"))
    start = state.npc_positions["patrol_guard"]

    visited = [start]
    for tick in range(60):
        target = (3, 8) if tick % 2 == 0 else (4, 8)
        assert state.try_step(target).moved
        visited.append(state.npc_positions["patrol_guard"])

    assert (24, 12) in visited
    assert visited.count(start) > 1

    for step in state.path_to((12, 8)):
        result = state.try_step(step)
    assert [request.source_id for request in result.requests] == ["doorway"]
