"""Camera math for the world view, in world pixels (no pygame dependency)."""

from __future__ import annotations


class Camera:
    """A view that follows a target and never shows past the map edges.

    A map smaller than the view on an axis is centered on that axis instead.
    """

    def __init__(self, view_size: tuple[int, int], world_size: tuple[int, int]) -> None:
        self.view_size = view_size
        self.world_size = world_size
        self.offset: tuple[int, int] = (0, 0)

    def follow(self, target: tuple[float, float]) -> tuple[int, int]:
        """Center on `target`, clamped to the map, and return the new offset."""
        self.offset = (
            _axis_offset(target[0], self.view_size[0], self.world_size[0]),
            _axis_offset(target[1], self.view_size[1], self.world_size[1]),
        )
        return self.offset

    def to_world(self, view_position: tuple[int, int]) -> tuple[int, int]:
        return view_position[0] + self.offset[0], view_position[1] + self.offset[1]

    def to_view(self, world_position: tuple[int, int]) -> tuple[int, int]:
        return world_position[0] - self.offset[0], world_position[1] - self.offset[1]


def _axis_offset(target: float, view: int, world: int) -> int:
    if world <= view:
        return (world - view) // 2
    return max(0, min(round(target - view / 2), world - view))
