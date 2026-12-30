"""Pure-Python logical tile grid shared by exploration and, later, combat."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

Position = tuple[int, int]


class Cover(str, Enum):
    """Protection a tile offers against attacks."""

    NONE = "none"
    HALF = "half"
    FULL = "full"


@dataclass
class Tile:
    """One grid cell (5 ft)."""

    is_walkable: bool = True
    movement_cost: int = 1
    blocks_vision: bool = False
    cover: Cover = Cover.NONE
    elevation: int = 0
    is_stairs: bool = False
    terrain: str = "floor"
    occupant: str | None = None
    ground_effects: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.movement_cost < 1:
            raise ValueError(f"movement_cost must be at least 1, got {self.movement_cost}.")


class GridMap:
    """Rectangular grid of tiles, addressed as `(x, y)`, holding at most one entity per tile."""

    def __init__(self, rows: list[list[Tile]]) -> None:
        if not rows or not rows[0]:
            raise ValueError("A grid needs at least one tile.")
        if any(len(row) != len(rows[0]) for row in rows):
            raise ValueError("All grid rows must have the same length.")
        self._rows = [list(row) for row in rows]
        self.width = len(rows[0])
        self.height = len(rows)

    def in_bounds(self, position: Position) -> bool:
        x, y = position
        return 0 <= x < self.width and 0 <= y < self.height

    def tile(self, position: Position) -> Tile:
        if not self.in_bounds(position):
            raise IndexError(f"Position {position} is outside the {self.width}x{self.height} grid.")
        x, y = position
        return self._rows[y][x]

    def place(self, entity_id: str, position: Position) -> None:
        """Put an entity on a free walkable tile."""
        tile = self.tile(position)
        if not tile.is_walkable:
            raise ValueError(f"Tile {position} is not walkable.")
        if tile.occupant is not None:
            raise ValueError(f"Tile {position} is already occupied by '{tile.occupant}'.")
        tile.occupant = entity_id

    def move(self, start: Position, end: Position) -> None:
        """Relocate the entity on `start`. Step legality is checked by `pathfinding`."""
        entity_id = self._occupant_at(start)
        if start == end:
            return
        self.place(entity_id, end)
        self.tile(start).occupant = None

    def remove(self, position: Position) -> str:
        """Take the entity off a tile and return its id."""
        entity_id = self._occupant_at(position)
        self.tile(position).occupant = None
        return entity_id

    def _occupant_at(self, position: Position) -> str:
        occupant = self.tile(position).occupant
        if occupant is None:
            raise ValueError(f"Tile {position} is empty.")
        return occupant
