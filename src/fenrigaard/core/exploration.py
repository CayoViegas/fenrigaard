"""Pure-Python exploration rules: the party leader, patrolling NPCs, the world tick, triggers."""

from __future__ import annotations

from dataclasses import dataclass

from fenrigaard.core.grid import GridMap, Position
from fenrigaard.core.maps import MapData, NpcDef
from fenrigaard.core.pathfinding import chebyshev, find_path, step_cost

_LEADER_OCCUPANT = "leader"
# NPC occupant ids are prefixed, so no authored id can collide with the leader's.
_NPC_PREFIX = "npc:"


@dataclass(frozen=True)
class MessageRequest:
    """A request to show a short message. `speaker` is None for triggers."""

    speaker: str | None
    text: str
    source_id: str


@dataclass(frozen=True)
class EventRequest:
    """A request to run a narrative event from a node. `speaker` is None for triggers."""

    event_id: str
    node_id: str
    source_id: str
    speaker: str | None


@dataclass(frozen=True)
class ServiceRequest:
    """A request for an NPC's service (one of `maps.SERVICES`)."""

    service: str
    speaker: str
    text: str
    source_id: str


@dataclass(frozen=True)
class ExitRequest:
    """The leader stepped onto an exit; pass `source_id` to `WorldState.use_exit`."""

    source_id: str


InteractionRequest = MessageRequest | EventRequest | ServiceRequest
StepRequest = MessageRequest | EventRequest | ExitRequest


@dataclass(frozen=True)
class NpcMove:
    """One patrol step taken during a tick."""

    npc_id: str
    start: Position
    end: Position


@dataclass(frozen=True)
class StepResult:
    """Outcome of one attempted leader step."""

    moved: bool
    npc_moves: tuple[NpcMove, ...] = ()
    requests: tuple[StepRequest, ...] = ()
    # Steps of a hostile NPC walking up to the leader, in order, after this step.
    approach: tuple[NpcMove, ...] = ()


@dataclass
class _Patrol:
    """An NPC's precomputed route: the way to the first waypoint, then the repeating loop."""

    approach: list[Position]
    loop: list[Position]
    steps_taken: int = 0

    def next_tile(self) -> Position | None:
        if self.steps_taken < len(self.approach):
            return self.approach[self.steps_taken]
        if not self.loop:
            return None
        return self.loop[(self.steps_taken - len(self.approach)) % len(self.loop)]


class ExplorationState:
    """The live state of one map.

    Takes ownership of `map_data.grid`, which must not have occupants yet.
    `resolved_events` and `fallen_npcs` (the dead) are kept by reference; call
    `remove_hidden_npcs` after adding to them.
    """

    def __init__(
        self,
        map_data: MapData,
        resolved_events: set[str] | None = None,
        fallen_npcs: set[str] | None = None,
    ) -> None:
        self.grid: GridMap = map_data.grid
        self.tick = 0
        self.fired_triggers: set[str] = set()
        self.resolved_events: set[str] = set() if resolved_events is None else resolved_events
        self.fallen_npcs: set[str] = set() if fallen_npcs is None else fallen_npcs
        self.leader_position = map_data.spawn
        self._triggers = map_data.triggers
        self._exits = map_data.exits
        self._npcs = {npc.id: npc for npc in map_data.npcs}
        self._npc_positions = {npc.id: npc.position for npc in map_data.npcs}
        # Routes are planned before anyone is placed: a patrol waits for whoever is in
        # its way rather than walking around them.
        self._patrols = {npc.id: self._plan_patrol(npc) for npc in map_data.npcs}

        self.grid.place(_LEADER_OCCUPANT, self.leader_position)
        for npc in map_data.npcs:
            self.grid.place(_NPC_PREFIX + npc.id, npc.position)
        self.remove_hidden_npcs()

    def remove_hidden_npcs(self) -> None:
        """Take the dead, and NPCs whose `hide_after_event` is resolved, off the map."""
        hidden = [
            npc.id
            for npc in self._npcs.values()
            if npc.id in self.fallen_npcs or npc.hide_after_event in self.resolved_events
        ]
        for npc_id in hidden:
            self.grid.remove(self._npc_positions.pop(npc_id))
            del self._npcs[npc_id]
            del self._patrols[npc_id]

    def leave(self) -> None:
        """Free the leader's tile when travelling to another map."""
        self.grid.remove(self.leader_position)

    def enter(self, position: Position) -> None:
        """Put the leader back on the map, at `position` or the closest free tile to it."""
        self.leader_position = self.free_tile_near(position)
        self.grid.place(_LEADER_OCCUPANT, self.leader_position)

    def lift_npc(self, npc_id: str) -> Position:
        """Free an NPC's tile while it takes part in a fight; returns where it stood."""
        position = self._npc_positions[npc_id]
        self.grid.remove(position)
        return position

    def put_npc(self, npc_id: str, position: Position) -> None:
        """Put a lifted NPC back, on `position` or the closest free tile to it."""
        tile = self.free_tile_near(position)
        if tile != position:  # Its patrol route no longer starts where it stands.
            self._patrols[npc_id] = _Patrol(approach=[], loop=[])
        self.grid.place(_NPC_PREFIX + npc_id, tile)
        self._npc_positions[npc_id] = tile

    def free_tile_near(self, position: Position) -> Position:
        """The free tile closest to `position` by walking, which may be itself."""
        frontier, seen = [position], {position}
        for x, y in frontier:  # Breadth-first: the list grows while it is walked.
            if self.grid.tile((x, y)).occupant is None:
                return (x, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    neighbor = (x + dx, y + dy)
                    if neighbor not in seen and step_cost(self.grid, (x, y), neighbor) is not None:
                        seen.add(neighbor)
                        frontier.append(neighbor)
        raise ValueError(f"No free tile near {position}.")

    @property
    def npc_positions(self) -> dict[str, Position]:
        return dict(self._npc_positions)

    def try_step(self, target: Position) -> StepResult:
        """Move the leader to an adjacent tile. Only a successful step advances the world."""
        if (
            step_cost(self.grid, self.leader_position, target) is None
            or self.grid.tile(target).occupant is not None
        ):
            return StepResult(moved=False)

        self.grid.move(self.leader_position, target)
        self.leader_position = target
        self.tick += 1
        npc_moves = self._advance_patrols()
        requests = self._enter_triggers(target) + self._enter_exits(target)
        approach: tuple[NpcMove, ...] = ()
        if not any(isinstance(request, (EventRequest, ExitRequest)) for request in requests):
            approach, confrontation = self._approach_leader()
            requests += confrontation
        return StepResult(
            moved=True, npc_moves=npc_moves, requests=requests, approach=approach
        )

    def _approach_leader(self) -> tuple[tuple[NpcMove, ...], tuple[EventRequest, ...]]:
        """Walk the nearest hostile NPC that noticed the leader up to them.

        It notices within `aggro_radius` tiles, if the way there is not much longer than
        that, so a wall in between hides the leader.
        """
        spotters: list[tuple[int, NpcDef, list[Position]]] = []
        for npc in self._npcs.values():
            event = npc.event
            if event is None or event.event_id in self.resolved_events:
                continue
            if chebyshev(self.leader_position, self._npc_positions[npc.id]) > npc.aggro_radius:
                continue
            route = self._route_to_leader(npc.id)
            if route is not None and len(route) <= npc.aggro_radius + 2:
                spotters.append((len(route), npc, route))
        if not spotters:
            return (), ()

        _, npc, route = min(spotters, key=lambda spotter: spotter[0])
        moves: list[NpcMove] = []
        for tile in route:
            start = self._npc_positions[npc.id]
            self.grid.move(start, tile)
            self._npc_positions[npc.id] = tile
            moves.append(NpcMove(npc.id, start, tile))
        self._patrols[npc.id] = _Patrol(approach=[], loop=[])
        assert npc.event is not None
        request = EventRequest(npc.event.event_id, npc.event.node_id, npc.id, npc.name)
        return tuple(moves), (request,)

    def _route_to_leader(self, npc_id: str) -> list[Position] | None:
        """Shortest way to a tile beside the leader; empty if already there, else None."""
        if self._is_adjacent(npc_id):
            return []
        x, y = self.leader_position
        start = self._npc_positions[npc_id]
        routes = [
            find_path(self.grid, start, (x + dx, y + dy))
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if dx or dy
        ]
        return min((route for route in routes if route), key=len, default=None)

    def path_to(self, goal: Position) -> list[Position]:
        """Cheapest route for the leader to `goal`, or an empty list."""
        return find_path(self.grid, self.leader_position, goal)

    def path_next_to(self, npc_id: str) -> list[Position]:
        """Cheapest route to a tile adjacent to an NPC.

        Empty when the leader is already adjacent or no such tile can be reached.
        """
        x, y = self._npc_positions[npc_id]
        if self._is_adjacent(npc_id):
            return []
        routes = [
            self.path_to((x + dx, y + dy))
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if dx or dy
        ]
        return min((route for route in routes if route), key=self._route_rank, default=[])

    def interact(self, npc_id: str | None = None) -> InteractionRequest | None:
        """Talk to an adjacent NPC: the given one, or the closest (orthogonal first)."""
        if npc_id is None:
            adjacent = [other for other in self._npcs if self._is_adjacent(other)]
            if not adjacent:
                return None
            npc_id = min(adjacent, key=self._manhattan_to_leader)
        elif not self._is_adjacent(npc_id):
            return None
        return self._npc_request(self._npcs[npc_id])

    def _npc_request(self, npc: NpcDef) -> InteractionRequest:
        """An unresolved event comes first, then the service, then the message."""
        if npc.event is not None and npc.event.event_id not in self.resolved_events:
            return EventRequest(npc.event.event_id, npc.event.node_id, npc.id, npc.name)
        if npc.service is not None:
            return ServiceRequest(npc.service, npc.name, npc.message, npc.id)
        return MessageRequest(speaker=npc.name, text=npc.message, source_id=npc.id)

    def _is_adjacent(self, npc_id: str) -> bool:
        return chebyshev(self.leader_position, self._npc_positions[npc_id]) == 1

    def _manhattan_to_leader(self, npc_id: str) -> int:
        x, y = self._npc_positions[npc_id]
        return abs(x - self.leader_position[0]) + abs(y - self.leader_position[1])

    def _route_rank(self, route: list[Position]) -> tuple[int, int]:
        """Order routes like `find_path` does: by cost, then by diagonal steps."""
        steps = list(zip([self.leader_position, *route], route))
        return (
            sum(step_cost(self.grid, a, b) for a, b in steps),
            sum(a[0] != b[0] and a[1] != b[1] for a, b in steps),
        )

    def _plan_patrol(self, npc: NpcDef) -> _Patrol:
        if not npc.waypoints:
            return _Patrol(approach=[], loop=[])

        def leg(start: Position, end: Position) -> list[Position]:
            route = find_path(self.grid, start, end)
            if not route and start != end:
                raise ValueError(f"NPC '{npc.id}' cannot walk from {start} to {end}.")
            return route

        first = npc.waypoints[0]
        following = [*npc.waypoints[1:], first]
        return _Patrol(
            approach=leg(npc.position, first),
            loop=[tile for a, b in zip(npc.waypoints, following) for tile in leg(a, b)],
        )

    def _advance_patrols(self) -> tuple[NpcMove, ...]:
        """Move each patrolling NPC one step, in map order, unless its next tile is taken."""
        moves: list[NpcMove] = []
        for npc_id, patrol in self._patrols.items():
            target = patrol.next_tile()
            if target is None or self.grid.tile(target).occupant is not None:
                continue
            start = self._npc_positions[npc_id]
            self.grid.move(start, target)
            self._npc_positions[npc_id] = target
            patrol.steps_taken += 1
            moves.append(NpcMove(npc_id, start, target))
        return tuple(moves)

    def _enter_triggers(self, position: Position) -> tuple[StepRequest, ...]:
        requests: list[StepRequest] = []
        for trigger in self._triggers:
            if trigger.position != position:
                continue
            event = trigger.event
            if event is not None:
                if event.event_id in self.resolved_events:
                    continue
            elif trigger.id in self.fired_triggers:
                continue
            if trigger.message is not None:
                requests.append(
                    MessageRequest(speaker=None, text=trigger.message, source_id=trigger.id)
                )
            if event is not None:
                requests.append(EventRequest(event.event_id, event.node_id, trigger.id, None))
            elif trigger.once:
                self.fired_triggers.add(trigger.id)
        return tuple(requests)

    def _enter_exits(self, position: Position) -> tuple[StepRequest, ...]:
        return tuple(ExitRequest(exit.id) for exit in self._exits if exit.position == position)
