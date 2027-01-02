"""Step rules and A* pathfinding on the logical grid (8 directions, Chebyshev distance)."""

from __future__ import annotations

import heapq
from collections.abc import Callable
from dataclasses import dataclass

from fenrigaard.core.grid import GridMap, Position

# Orthogonal directions first: together with insertion order this fixes tie-breaking.
_DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1))


def chebyshev(a: Position, b: Position) -> int:
    """Grid distance where a diagonal counts as 1."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def step_cost(grid: GridMap, a: Position, b: Position) -> int | None:
    """Return the movement cost of the step `a -> b`, or None if the terrain forbids it.

    Occupants are ignored; callers decide whether an occupied destination is allowed.
    """
    if chebyshev(a, b) != 1:
        return None
    cost = _terrain_cost(grid, a, b)
    if cost is None or a[0] == b[0] or a[1] == b[1]:
        return cost
    # No corner cutting: each tile beside a diagonal must be crossable from origin to destination.
    for side in ((b[0], a[1]), (a[0], b[1])):
        if _terrain_cost(grid, a, side) is None or _terrain_cost(grid, side, b) is None:
            return None
    return cost


def _terrain_cost(grid: GridMap, a: Position, b: Position) -> int | None:
    """Cost of entering `b` from `a`, without the diagonal corner rule."""
    if not (grid.in_bounds(a) and grid.in_bounds(b)):
        return None
    origin, target = grid.tile(a), grid.tile(b)
    if not target.is_walkable:
        return None
    climb = target.elevation - origin.elevation
    if abs(climb) > 1 and not (origin.is_stairs or target.is_stairs):
        return None
    return target.movement_cost + max(0, climb)


def find_path(grid: GridMap, start: Position, goal: Position) -> list[Position]:
    """Return the cheapest route from `start` (excluded) to `goal`, or an empty list.

    Occupied tiles are impassable. Among equally cheap routes, the one with the fewest
    diagonal steps wins, so straight lines stay straight.
    """
    if start == goal or not grid.in_bounds(goal):
        return []

    came_from: dict[Position, Position] = {}
    best: dict[Position, tuple[int, int]] = {start: (0, 0)}  # (cost, diagonal steps)
    counter = 0
    frontier = [((chebyshev(start, goal), 0), counter, (0, 0), start)]

    while frontier:
        _, _, reached, current = heapq.heappop(frontier)
        if current == goal:
            path = [current]
            while came_from[path[-1]] != start:
                path.append(came_from[path[-1]])
            return path[::-1]
        if reached > best[current]:
            continue
        for dx, dy in _DIRECTIONS:
            neighbor = (current[0] + dx, current[1] + dy)
            cost = step_cost(grid, current, neighbor)
            if cost is None or grid.tile(neighbor).occupant is not None:
                continue
            total = (reached[0] + cost, reached[1] + (1 if dx and dy else 0))
            if neighbor in best and total >= best[neighbor]:
                continue
            best[neighbor] = total
            came_from[neighbor] = current
            counter += 1
            priority = (total[0] + chebyshev(neighbor, goal), total[1])
            heapq.heappush(frontier, (priority, counter, total, neighbor))

    return []


@dataclass(frozen=True)
class Move:
    """A legal destination: what it costs and the route there (start excluded)."""

    cost: int
    path: tuple[Position, ...]


def reachable_tiles(
    grid: GridMap, start: Position, budget: int, can_pass: Callable[[str], bool]
) -> dict[Position, Move]:
    """Return every tile the creature on `start` can end on within `budget` movement.

    `can_pass` says whether an occupant (by id) may be walked through, as allies can;
    other occupants block. No move ends on an occupied tile. Routes are the cheapest,
    then those with the fewest diagonal steps.
    """
    routes: dict[Position, tuple[Position, ...]] = {start: ()}
    best: dict[Position, tuple[int, int]] = {start: (0, 0)}  # (cost, diagonal steps)
    counter = 0
    frontier = [((0, 0), counter, start)]

    while frontier:
        reached, _, current = heapq.heappop(frontier)
        if reached > best[current]:
            continue
        for dx, dy in _DIRECTIONS:
            neighbor = (current[0] + dx, current[1] + dy)
            cost = step_cost(grid, current, neighbor)
            if cost is None or reached[0] + cost > budget:
                continue
            occupant = grid.tile(neighbor).occupant
            if occupant is not None and not can_pass(occupant):
                continue
            total = (reached[0] + cost, reached[1] + (1 if dx and dy else 0))
            if neighbor in best and total >= best[neighbor]:
                continue
            best[neighbor] = total
            routes[neighbor] = (*routes[current], neighbor)
            counter += 1
            heapq.heappush(frontier, (total, counter, neighbor))

    return {
        position: Move(best[position][0], path)
        for position, path in routes.items()
        if position != start and grid.tile(position).occupant is None
    }
