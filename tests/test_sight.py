"""Tests for line of sight, half cover, elevation, range, and melee reach."""

from itertools import product

import pytest

from fenrigaard.core.grid import Cover, GridMap, Tile
from fenrigaard.core.sight import (
    elevation_modifier,
    has_half_cover,
    has_line_of_sight,
    in_range,
    melee_reaches,
)


def make_grid(*rows: str, elevation: tuple[str, ...] = ()) -> GridMap:
    """Build a grid from symbols: `.` floor, `#` wall, `P` pillar, `t` table."""
    kinds = {
        ".": {},
        "#": {"is_walkable": False, "blocks_vision": True, "cover": Cover.FULL},
        "P": {"is_walkable": False, "blocks_vision": True, "cover": Cover.HALF},
        "t": {"is_walkable": False, "cover": Cover.HALF},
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


def open_grid(**obstacles: tuple[int, int]) -> GridMap:
    """A 9x9 floor with tables on the given tiles."""
    rows = [["."] * 9 for _ in range(9)]
    for x, y in obstacles.values():
        rows[y][x] = "t"
    return make_grid(*["".join(row) for row in rows])


def test_sight_is_clear_on_open_ground():
    assert has_line_of_sight(make_grid(".....", "....."), (0, 0), (4, 1))


@pytest.mark.parametrize("obstacle", ["#", "P"])
def test_vision_blocking_tiles_block_sight(obstacle):
    assert not has_line_of_sight(make_grid(f"..{obstacle}.."), (0, 0), (4, 0))


def test_low_obstacles_and_creatures_do_not_block_sight():
    grid = make_grid("..t..")
    grid.place("guard", (1, 0))

    assert has_line_of_sight(grid, (0, 0), (4, 0))


def test_every_tile_the_line_crosses_counts():
    # The segment (0,0)-(3,1) crosses (1,0) and (2,1) as well as the tiles next to them.
    for wall in [(1, 0), (2, 1)]:
        rows = [["."] * 4 for _ in range(2)]
        rows[wall[1]][wall[0]] = "#"
        grid = make_grid(*["".join(row) for row in rows])

        assert not has_line_of_sight(grid, (0, 0), (3, 1))


def test_sight_passes_one_corner_but_not_between_two_walls():
    assert has_line_of_sight(make_grid(".#", ".."), (0, 0), (1, 1))
    assert not has_line_of_sight(make_grid(".#", "#."), (0, 0), (1, 1))


def test_ground_higher_than_both_ends_blocks_sight():
    assert not has_line_of_sight(make_grid("...", elevation=("010",)), (0, 0), (2, 0))


@pytest.mark.parametrize("levels", ["110", "011", "111", "210", "101"])
def test_ground_no_higher_than_one_end_does_not_block_sight(levels):
    assert has_line_of_sight(make_grid("...", elevation=(levels,)), (0, 0), (2, 0))


def test_sight_is_symmetric():
    grid = make_grid(".....", ".#...", "...P.", ".....", "..#..")
    tiles = list(product(range(5), range(5)))

    for a, b in product(tiles, tiles):
        assert has_line_of_sight(grid, a, b) == has_line_of_sight(grid, b, a), (a, b)


@pytest.mark.parametrize("obstacle", [(5, 4), (5, 3), (5, 5)])
def test_cover_from_a_straight_attack(obstacle):
    assert has_half_cover(open_grid(a=obstacle), (8, 4), (4, 4))


@pytest.mark.parametrize("obstacle", [(4, 3), (4, 5), (3, 4), (3, 3), (3, 5), (6, 4)])
def test_no_cover_from_obstacles_off_the_attackers_side(obstacle):
    assert not has_half_cover(open_grid(a=obstacle), (8, 4), (4, 4))


@pytest.mark.parametrize(
    ("obstacle", "covered"),
    [((5, 3), True), ((5, 4), True), ((4, 3), True), ((5, 5), False), ((3, 3), False)],
)
def test_cover_from_a_diagonal_attack(obstacle, covered):
    assert has_half_cover(open_grid(a=obstacle), (7, 1), (4, 4)) is covered


def test_walls_beside_the_target_also_give_half_cover():
    assert has_half_cover(make_grid("...#."), (0, 0), (4, 0))


def test_no_cover_for_an_adjacent_attacker():
    assert not has_half_cover(open_grid(a=(5, 3)), (5, 4), (4, 4))


@pytest.mark.parametrize(
    ("target", "expected"), [((3, 3), True), ((4, 0), False), ((0, 3), True), ((0, 0), True)]
)
def test_range_uses_chebyshev_distance(target, expected):
    assert in_range((0, 0), target, 3) is expected


@pytest.mark.parametrize(
    ("levels", "modifier"), [("00", 0), ("10", 2), ("30", 2), ("01", -2), ("03", -2)]
)
def test_elevation_modifier(levels, modifier):
    grid = make_grid("..", elevation=(levels,))

    assert elevation_modifier(grid, (0, 0), (1, 0)) == modifier


@pytest.mark.parametrize(
    ("levels", "reaches"), [("00", True), ("01", True), ("10", True), ("02", False), ("20", False)]
)
def test_melee_reaches_at_most_one_level(levels, reaches):
    assert melee_reaches(make_grid("..", elevation=(levels,)), (0, 0), (1, 0)) is reaches


@pytest.mark.parametrize("target", [(0, 0), (2, 0), (2, 2)])
def test_melee_needs_an_adjacent_target(target):
    assert not melee_reaches(make_grid("...", "...", "..."), (0, 0), target)


def test_melee_does_not_pass_between_two_walls():
    assert not melee_reaches(make_grid(".#", "#."), (0, 0), (1, 1))
