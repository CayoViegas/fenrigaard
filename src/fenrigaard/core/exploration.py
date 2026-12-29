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
    requests: tuple[MessageRequest, ...] = ()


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
    """The live state of one map visit.

    Takes ownership of `map_data.grid`, which must not have occupants yet.
    """

    def __init__(self, map_data: MapData) -> None:
        self.grid: GridMap = map_data.grid
        self.tick = 0
        self.fired_triggers: set[str] = set()
        self.leader_position = map_data.spawn
        self._triggers = map_data.triggers
        self._npcs = {npc.id: npc for npc in map_data.npcs}
        self._npc_positions = {npc.id: npc.position for npc in map_data.npcs}
        # Routes are planned before anyone is placed: a patrol waits for whoever is in
        # its way rather than walking around them.
        self._patrols = {npc.id: self._plan_patrol(npc) for npc in map_data.npcs}

        self.grid.place(_LEADER_OCCUPANT, self.leader_position)
        for npc in map_data.npcs:
            self.grid.place(_NPC_PREFIX + npc.id, npc.position)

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
        return StepResult(
            moved=True,
            npc_moves=self._advance_patrols(),
            requests=self._enter_triggers(target),
        )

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

    def interact(self, npc_id: str | None = None) -> MessageRequest | None:
        """Talk to an adjacent NPC: the given one, or the closest (orthogonal first)."""
        if npc_id is None:
            adjacent = [other for other in self._npcs if self._is_adjacent(other)]
            if not adjacent:
                return None
            npc_id = min(adjacent, key=self._manhattan_to_leader)
        elif not self._is_adjacent(npc_id):
            return None
        npc = self._npcs[npc_id]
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

    def _enter_triggers(self, position: Position) -> tuple[MessageRequest, ...]:
        requests: list[MessageRequest] = []
        for trigger in self._triggers:
            if trigger.position != position or trigger.id in self.fired_triggers:
                continue
            if trigger.once:
                self.fired_triggers.add(trigger.id)
            requests.append(
                MessageRequest(speaker=None, text=trigger.message, source_id=trigger.id)
            )
        return tuple(requests)
