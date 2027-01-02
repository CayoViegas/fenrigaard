"""Line of sight, half cover, elevation, range, and melee reach on the logical grid."""

from __future__ import annotations

from collections.abc import Iterator

from fenrigaard.core.grid import Cover, GridMap, Position
from fenrigaard.core.pathfinding import chebyshev

_ELEVATION_BONUS = 2


def has_line_of_sight(grid: GridMap, a: Position, b: Position) -> bool:
    """Whether the line between the two tile centers is unobstructed.

    Vision-blocking tiles and ground higher than both ends obstruct it; creatures do not.
    Where the line passes exactly through a corner, both tiles beside it must obstruct.
    The result is the same in both directions.
    """
    top = max(grid.tile(a).elevation, grid.tile(b).elevation)

    def obstructs(position: Position) -> bool:
        tile = grid.tile(position)
        return tile.blocks_vision or tile.elevation > top

    return not any(
        all(obstructs(position) for position in crossed)
        for crossed in _crossed_tiles(a, b)
        if b not in crossed
    )


def _crossed_tiles(a: Position, b: Position) -> Iterator[tuple[Position, ...]]:
    """Walk the segment `a -> b` (supercover), yielding what it crosses after `a`.

    Each item is the tile entered, or the two tiles beside a corner the line goes through.
    """
    (x, y), (end_x, end_y) = a, b
    width, height = abs(end_x - x), abs(end_y - y)
    step_x = 1 if end_x > x else -1
    step_y = 1 if end_y > y else -1
    moved_x = moved_y = 0
    while moved_x < width or moved_y < height:
        # Negative: the next vertical edge comes first; zero: both edges meet in a corner.
        side = (1 + 2 * moved_x) * height - (1 + 2 * moved_y) * width
        if side == 0:
            yield (x + step_x, y), (x, y + step_y)
        if side <= 0:
            x += step_x
            moved_x += 1
        if side >= 0:
            y += step_y
            moved_y += 1
        yield ((x, y),)


def has_half_cover(grid: GridMap, attacker: Position, target: Position) -> bool:
    """Whether an obstacle beside the target, on the attacker's side, shields it.

    "On the attacker's side" means within 45 degrees of the direction to the attacker.
    An adjacent attacker is never hindered. Callers apply this to ranged attacks only.
    """
    if chebyshev(attacker, target) <= 1:
        return False
    toward_x, toward_y = attacker[0] - target[0], attacker[1] - target[1]
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            dot = dx * toward_x + dy * toward_y
            # cos(angle) >= cos(45), squared to stay in integers.
            if dot <= 0 or 2 * dot**2 < (dx**2 + dy**2) * (toward_x**2 + toward_y**2):
                continue
            beside = (target[0] + dx, target[1] + dy)
            if grid.in_bounds(beside) and grid.tile(beside).cover is not Cover.NONE:
                return True
    return False


def in_range(attacker: Position, target: Position, range_tiles: int) -> bool:
    """Whether the target is within `range_tiles`, a diagonal counting as 1."""
    return chebyshev(attacker, target) <= range_tiles


def elevation_modifier(grid: GridMap, attacker: Position, target: Position) -> int:
    """Attack roll modifier: +2 from higher ground, -2 from lower ground."""
    difference = grid.tile(attacker).elevation - grid.tile(target).elevation
    if difference == 0:
        return 0
    return _ELEVATION_BONUS if difference > 0 else -_ELEVATION_BONUS


def melee_reaches(grid: GridMap, attacker: Position, target: Position) -> bool:
    """Whether the target is adjacent, at most one level away, and not behind a corner."""
    return (
        chebyshev(attacker, target) == 1
        and abs(grid.tile(attacker).elevation - grid.tile(target).elevation) <= 1
        and has_line_of_sight(grid, attacker, target)
    )
