"""Pure-Python definitions of a loaded map."""

from __future__ import annotations

from dataclasses import dataclass

from fenrigaard.core.grid import GridMap, Position


SERVICES = ("long_rest", "training")


@dataclass(frozen=True)
class EventRef:
    """A narrative event and the node it starts at."""

    event_id: str
    node_id: str


@dataclass(frozen=True)
class NpcDef:
    """A non-player character as authored: where it starts, patrols, says, and offers.

    `event` runs before `service` or `message` until it is resolved. The NPC leaves the
    map once `hide_after_event` is resolved. With an `aggro_radius`, it walks up to a
    leader who comes that close and starts its event.
    """

    id: str
    name: str
    sprite_id: str
    position: Position
    waypoints: tuple[Position, ...]
    message: str
    event: EventRef | None = None
    hide_after_event: str | None = None
    service: str | None = None
    aggro_radius: int = 0


@dataclass(frozen=True)
class TriggerDef:
    """A tile that shows a message or starts an event when entered.

    `once` limits the message. An event instead fires until it is resolved.
    """

    id: str
    position: Position
    once: bool
    message: str | None = None
    event: EventRef | None = None


@dataclass(frozen=True)
class ExitDef:
    """A tile that leads to another map, optionally locked behind story progress."""

    id: str
    position: Position
    target_map: str
    target_position: Position
    required_flag: str | None = None
    required_events: tuple[str, ...] = ()
    locked_message: str | None = None


@dataclass(frozen=True)
class MapData:
    """A loaded map. The grid is mutable and starts without occupants."""

    id: str
    name: str
    grid: GridMap
    spawn: Position
    npcs: tuple[NpcDef, ...]
    triggers: tuple[TriggerDef, ...]
    exits: tuple[ExitDef, ...] = ()
