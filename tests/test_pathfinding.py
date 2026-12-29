"""Tests for step rules and A* pathfinding."""

from itertools import product

import pytest

from fenrigaard.core.grid import GridMap, Position, Tile
from fenrigaard.core.pathfinding import chebyshev, find_path, step_cost


def make_grid(*rows: str, elevation: tuple[str, ...] = ()) -> GridMap:
    """Build a grid from symbols: `.` floor, `#` wall, `~` mud, `S` stairs."""
    kinds = {
        ".": {},
        "#": {"is_walkable": False},
        "~": {"movement_cost": 2},
        "S": {"is_stairs": True},
    }
    return GridMap(
        [
            [
                Tile(**kinds[symbol], elevation=int(elevation[y][x]) if elevation else 0)
                for x, symbol in enumerate(row)
            ]
            for y, row in enumerate(rows)
        ]
    )


def path_cost(grid: GridMap, start: Position, path: list[Position]) -> int:
    costs = [step_cost(grid, a, b) for a, b in zip([start, *path], path)]
    assert None not in costs
    return sum(costs)


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [((0, 0), (0, 0), 0), ((0, 0), (3, 1), 3), ((2, 5), (0, 0), 5), ((1, 1), (2, 2), 1)],
)
def test_chebyshev(a, b, distance):
    assert chebyshev(a, b) == distance


def test_step_cost_allows_all_eight_directions():
    grid = make_grid("...", "...", "...")
    neighbors = [(x, y) for x in range(3) for y in range(3) if (x, y) != (1, 1)]

    assert [step_cost(grid, (1, 1), target) for target in neighbors] == [1] * 8


@pytest.mark.parametrize(("a", "b"), [((0, 0), (0, 0)), ((0, 0), (2, 0)), ((0, 0), (2, 2))])
def test_step_cost_rejects_non_adjacent_tiles(a, b):
    assert step_cost(make_grid("...", "...", "..."), a, b) is None


def test_step_cost_rejects_walls_and_out_of_bounds():
    grid = make_grid(".#")

    assert step_cost(grid, (0, 0), (1, 0)) is None
    assert step_cost(grid, (0, 0), (-1, 0)) is None
    assert step_cost(grid, (-1, 0), (0, 0)) is None


def test_step_cost_uses_destination_movement_cost():
    grid = make_grid(".~")

    assert step_cost(grid, (0, 0), (1, 0)) == 2
    assert step_cost(grid, (1, 0), (0, 0)) == 1


def test_climbing_one_level_costs_one_extra_and_descending_is_free():
    grid = make_grid(".~", elevation=("01",))

    assert step_cost(grid, (0, 0), (1, 0)) == 3
    assert step_cost(grid, (1, 0), (0, 0)) == 1


def test_two_level_difference_needs_stairs():
    cliff = make_grid("..", elevation=("02",))
    assert step_cost(cliff, (0, 0), (1, 0)) is None
    assert step_cost(cliff, (1, 0), (0, 0)) is None

    for row in ("S.", ".S"):
        stairs = make_grid(row, elevation=("02",))
        assert step_cost(stairs, (0, 0), (1, 0)) == 3
        assert step_cost(stairs, (1, 0), (0, 0)) == 1


@pytest.mark.parametrize("rows", [(".#", ".."), ("..", "#."), (".#", "#.")])
def test_diagonal_cannot_cut_wall_corners(rows):
    assert step_cost(make_grid(*rows), (0, 0), (1, 1)) is None


def test_diagonal_cannot_cut_a_cliff_corner():
    grid = make_grid("..", "..", elevation=("02", "00"))

    assert step_cost(grid, (0, 0), (1, 1)) is None


@pytest.mark.parametrize(
    ("rows", "elevation"),
    [(("..", ".."), ("10", "12")), (("S.", ".."), ("03", "00"))],
)
def test_diagonal_requires_side_tiles_to_reach_the_destination(rows, elevation):
    grid = make_grid(*rows, elevation=elevation)

    assert step_cost(grid, (0, 0), (1, 1)) is None
    assert step_cost(grid, (1, 1), (0, 0)) is None


def test_diagonal_legality_is_symmetric():
    diagonals = [((0, 0), (1, 1)), ((1, 0), (0, 1))]
    for levels, stairs in product(product(range(4), repeat=4), product((False, True), repeat=4)):
        tiles = [Tile(elevation=level, is_stairs=flag) for level, flag in zip(levels, stairs)]
        grid = GridMap([tiles[:2], tiles[2:]])
        for a, b in diagonals:
            forward, backward = step_cost(grid, a, b), step_cost(grid, b, a)
            assert (forward is None) == (backward is None), (levels, stairs, a, b)


def test_occupants_do_not_block_corners():
    grid = make_grid("..", "..")
    grid.place("guard", (1, 0))
    grid.place("rat", (0, 1))

    assert step_cost(grid, (0, 0), (1, 1)) == 1
    assert find_path(grid, (0, 0), (1, 1)) == [(1, 1)]


def test_path_excludes_start_and_ends_at_goal():
    assert find_path(make_grid("...."), (0, 0), (3, 0)) == [(1, 0), (2, 0), (3, 0)]


def test_path_is_empty_when_start_is_goal():
    assert find_path(make_grid(".."), (0, 0), (0, 0)) == []


@pytest.mark.parametrize("goal", [(2, 0), (1, 0), (5, 0), (-1, 0)])
def test_path_is_empty_when_unreachable(goal):
    assert find_path(make_grid(".#."), (0, 0), goal) == []


def test_path_goes_around_walls_without_cutting_corners():
    grid = make_grid(".#.", ".#.", "...")

    assert find_path(grid, (0, 0), (2, 0)) == [(0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0)]


def test_path_prefers_cheaper_route_over_shorter_one():
    grid = make_grid(".~~~.", ".....")

    path = find_path(grid, (0, 0), (4, 0))

    assert path_cost(grid, (0, 0), path) == 4
    assert all(grid.tile(position).movement_cost == 1 for position in path)


def test_path_counts_climbing_cost():
    grid = make_grid("...", "...", elevation=("010", "000"))

    path = find_path(grid, (0, 0), (2, 0))

    assert path_cost(grid, (0, 0), path) == 2
    assert (1, 0) not in path


def test_path_treats_occupied_tiles_as_impassable():
    grid = make_grid("...", "...")
    grid.place("guard", (1, 0))

    assert find_path(grid, (0, 0), (2, 0)) == [(1, 1), (2, 0)]
    assert find_path(grid, (0, 0), (1, 0)) == []


def test_path_starts_from_an_occupied_tile():
    grid = make_grid("...")
    grid.place("hero", (0, 0))

    assert find_path(grid, (0, 0), (2, 0)) == [(1, 0), (2, 0)]


def test_path_keeps_straight_lines_straight():
    grid = make_grid(*["......."] * 5)

    assert find_path(grid, (0, 2), (6, 2)) == [(x, 2) for x in range(1, 7)]
    assert find_path(grid, (3, 0), (3, 4)) == [(3, y) for y in range(1, 5)]


def test_path_is_deterministic():
    grid = make_grid(".....", "..#..", ".....")

    paths = {tuple(find_path(grid, (0, 1), (4, 1))) for _ in range(5)}

    assert len(paths) == 1
