"""Pure-Python definitions of a loaded map."""

from __future__ import annotations

from dataclasses import dataclass

from fenrigaard.core.grid import GridMap, Position


@dataclass(frozen=True)
class NpcDef:
    """A non-player character as authored: where it starts, patrols, and says."""

    id: str
    name: str
    sprite_id: str
    position: Position
    waypoints: tuple[Position, ...]
    message: str


@dataclass(frozen=True)
class TriggerDef:
    """A tile that shows a message when entered."""

    id: str
    position: Position
    message: str
    once: bool


@dataclass(frozen=True)
class MapData:
    """A loaded map. The grid is mutable and starts without occupants."""

    id: str
    name: str
    grid: GridMap
    spawn: Position
    npcs: tuple[NpcDef, ...]
    triggers: tuple[TriggerDef, ...]
