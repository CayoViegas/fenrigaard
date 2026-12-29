"""Tests for the logical tile grid."""

import pytest

from fenrigaard.core.grid import Cover, GridMap, Tile


def make_grid(width: int = 3, height: int = 2) -> GridMap:
    return GridMap([[Tile() for _ in range(width)] for _ in range(height)])


def test_tile_exposes_default_fields():
    tile = Tile()

    assert tile.is_walkable is True
    assert tile.movement_cost == 1
    assert tile.blocks_vision is False
    assert tile.cover is Cover.NONE
    assert tile.elevation == 0
    assert tile.is_stairs is False
    assert tile.occupant is None
    assert tile.ground_effects == []


def test_tiles_do_not_share_ground_effects():
    first, second = Tile(), Tile()
    first.ground_effects.append("fire")

    assert second.ground_effects == []


def test_tile_rejects_movement_cost_below_one():
    with pytest.raises(ValueError, match="movement_cost"):
        Tile(movement_cost=0)


def test_grid_reports_size_and_bounds():
    grid = make_grid(width=3, height=2)

    assert (grid.width, grid.height) == (3, 2)
    assert grid.in_bounds((0, 0))
    assert grid.in_bounds((2, 1))
    assert not grid.in_bounds((3, 0))
    assert not grid.in_bounds((0, 2))
    assert not grid.in_bounds((-1, 0))


def test_tile_access_uses_x_then_y():
    wall = Tile(is_walkable=False)
    grid = GridMap([[Tile(), wall], [Tile(), Tile()]])

    assert grid.tile((1, 0)) is wall


@pytest.mark.parametrize("position", [(-1, 0), (0, -1), (3, 0), (0, 2)])
def test_tile_access_out_of_bounds_raises(position):
    with pytest.raises(IndexError):
        make_grid().tile(position)


@pytest.mark.parametrize("rows", [[], [[]], [[Tile()], [Tile(), Tile()]]])
def test_grid_rejects_empty_or_uneven_rows(rows):
    with pytest.raises(ValueError):
        GridMap(rows)


def test_place_move_and_remove_occupant():
    grid = make_grid()

    grid.place("hero", (0, 0))
    assert grid.tile((0, 0)).occupant == "hero"

    grid.move((0, 0), (1, 1))
    assert grid.tile((0, 0)).occupant is None
    assert grid.tile((1, 1)).occupant == "hero"

    assert grid.remove((1, 1)) == "hero"
    assert grid.tile((1, 1)).occupant is None


def test_a_tile_holds_only_one_entity():
    grid = make_grid()
    grid.place("hero", (0, 0))
    grid.place("guard", (1, 0))

    with pytest.raises(ValueError, match="occupied"):
        grid.place("rat", (0, 0))
    with pytest.raises(ValueError, match="occupied"):
        grid.move((1, 0), (0, 0))

    assert grid.tile((0, 0)).occupant == "hero"
    assert grid.tile((1, 0)).occupant == "guard"


def test_place_on_non_walkable_tile_raises():
    grid = GridMap([[Tile(is_walkable=False)]])

    with pytest.raises(ValueError, match="walkable"):
        grid.place("hero", (0, 0))


def test_move_or_remove_from_empty_tile_raises():
    grid = make_grid()

    with pytest.raises(ValueError, match="empty"):
        grid.move((0, 0), (1, 0))
    with pytest.raises(ValueError, match="empty"):
        grid.remove((0, 0))
