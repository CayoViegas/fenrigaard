"""Tests for the pure camera math (no display needed)."""

from __future__ import annotations

from fenrigaard.ui.camera import Camera


def test_follow_centers_the_target() -> None:
    camera = Camera(view_size=(640, 360), world_size=(1280, 768))
    assert camera.follow((600, 400)) == (280, 220)
    assert camera.offset == (280, 220)


def test_follow_stops_at_map_edges() -> None:
    camera = Camera(view_size=(640, 360), world_size=(1280, 768))
    assert camera.follow((0, 0)) == (0, 0)
    assert camera.follow((1280, 768)) == (640, 408)


def test_map_smaller_than_view_is_centered() -> None:
    camera = Camera(view_size=(640, 360), world_size=(320, 160))
    assert camera.follow((300, 10)) == (-160, -100)


def test_axes_are_handled_independently() -> None:
    camera = Camera(view_size=(640, 360), world_size=(1280, 160))
    assert camera.follow((700, 80)) == (380, -100)


def test_screen_and_world_coordinates_convert_through_the_offset() -> None:
    camera = Camera(view_size=(640, 360), world_size=(1280, 768))
    camera.follow((600, 400))
    assert camera.to_world((10, 20)) == (290, 240)
    assert camera.to_view((290, 240)) == (10, 20)
