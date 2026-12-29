"""Character sprite sheets (`assets/characters/<sprite_id>.png`) with drawn placeholders.

A sheet has one row per facing (down, left, right, up) and four walk-frame columns
of 32x48 pixels each. Column 0 is the standing pose.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pygame

Color = tuple[int, int, int]

FRAME_WIDTH = 32
FRAME_HEIGHT = 48
WALK_FRAMES = 4
FACINGS: tuple[str, ...] = ("down", "left", "right", "up")

_OUTLINE: Color = (20, 18, 24)
_SKIN: Color = (232, 188, 148)


class CharacterSprites:
    """Load and cache character sheets, drawing a placeholder when the file is missing."""

    def __init__(self, assets_dir: Path) -> None:
        self.sheets_dir = Path(assets_dir) / "characters"
        self._sheets: dict[str, pygame.Surface] = {}
        self._frames: dict[tuple[str, str, int], pygame.Surface] = {}

    def frame(self, sprite_id: str, facing: str, column: int) -> pygame.Surface:
        key = (sprite_id, facing, column % WALK_FRAMES)
        cached = self._frames.get(key)
        if cached is None:
            area = pygame.Rect(
                key[2] * FRAME_WIDTH, FACINGS.index(facing) * FRAME_HEIGHT,
                FRAME_WIDTH, FRAME_HEIGHT,
            )
            cached = self._frames[key] = self.sheet(sprite_id).subsurface(area)
        return cached

    def sheet(self, sprite_id: str) -> pygame.Surface:
        cached = self._sheets.get(sprite_id)
        if cached is None:
            cached = self._load(sprite_id) or _build_placeholder(sprite_id)
            self._sheets[sprite_id] = cached
        return cached

    def _load(self, sprite_id: str) -> pygame.Surface | None:
        """Return the sheet on disk, or None if it is missing, unreadable, or too small."""
        path = self.sheets_dir / f"{sprite_id}.png"
        if not path.is_file():
            return None
        try:
            sheet = pygame.image.load(str(path))
        except pygame.error:
            return None
        width, height = sheet.get_size()
        if width < FRAME_WIDTH * WALK_FRAMES or height < FRAME_HEIGHT * len(FACINGS):
            return None
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        return sheet


def _build_placeholder(sprite_id: str) -> pygame.Surface:
    digest = hashlib.sha256(sprite_id.encode("utf-8")).digest()
    tunic: Color = (70 + digest[0] % 150, 60 + digest[1] % 130, 70 + digest[2] % 150)
    hair: Color = (50 + digest[3] % 120, 35 + digest[4] % 80, 25 + digest[5] % 60)
    sheet = pygame.Surface(
        (FRAME_WIDTH * WALK_FRAMES, FRAME_HEIGHT * len(FACINGS)), pygame.SRCALPHA
    )
    for row, facing in enumerate(FACINGS):
        for column in range(WALK_FRAMES):
            origin = (column * FRAME_WIDTH, row * FRAME_HEIGHT)
            _draw_figure(sheet.subsurface((*origin, FRAME_WIDTH, FRAME_HEIGHT)), facing,
                         column, tunic, hair)
    return sheet


def _draw_figure(
    frame: pygame.Surface, facing: str, column: int, tunic: Color, hair: Color
) -> None:
    """Draw one pose: columns 1 and 3 are opposite strides, 0 and 2 stand."""
    stride = {1: 1, 3: -1}.get(column, 0)
    bob = 1 if stride else 0
    side = facing in ("left", "right")

    pygame.draw.ellipse(frame, (0, 0, 0, 90), (6, 41, 20, 7))
    for index, x in enumerate((11, 17)):
        if side:
            x += stride * (3 if index == 0 else -3)
        lift = 3 if stride == (1 if index == 0 else -1) else 0
        pygame.draw.rect(frame, _OUTLINE, (x - 1, 34, 6, 11 - lift))
        pygame.draw.rect(frame, (74, 58, 52), (x, 34, 4, 10 - lift))

    body = pygame.Rect(10 if side else 8, 21 + bob, 12 if side else 16, 16)
    pygame.draw.rect(frame, _OUTLINE, body.inflate(2, 2), border_radius=5)
    pygame.draw.rect(frame, tunic, body, border_radius=4)
    pygame.draw.line(frame, _OUTLINE, (body.left, body.bottom - 5), (body.right - 1, body.bottom - 5))
    if side:
        arm_x = 14 + stride * 3 * (-1 if facing == "left" else 1)
        pygame.draw.rect(frame, _OUTLINE, (arm_x, 24 + bob, 5, 10))
        pygame.draw.rect(frame, _SKIN, (arm_x + 1, 30 + bob, 3, 3))
    else:
        for index, x in enumerate((5, 24)):
            swing = stride * (1 if index == 0 else -1)
            pygame.draw.rect(frame, _OUTLINE, (x - 1, 22 + bob + swing, 5, 12))
            pygame.draw.rect(frame, tunic, (x, 23 + bob + swing, 3, 7))
            pygame.draw.rect(frame, _SKIN, (x, 30 + bob + swing, 3, 3))

    head = (16, 13 + bob)
    pygame.draw.circle(frame, _OUTLINE, head, 10)
    pygame.draw.circle(frame, hair if facing == "up" else _SKIN, head, 9)
    if facing == "up":
        return
    pygame.draw.rect(frame, hair, (8, 4 + bob, 16, 6), border_radius=3)
    if facing == "down":
        for x in (12, 18):
            pygame.draw.rect(frame, _OUTLINE, (x, 13 + bob, 2, 3))
        return
    left = facing == "left"
    pygame.draw.rect(frame, _OUTLINE, (10 if left else 20, 13 + bob, 2, 3))
    pygame.draw.rect(frame, _SKIN, (5 if left else 25, 14 + bob, 2, 3))
    pygame.draw.rect(frame, hair, (19 if left else 7, 6 + bob, 6, 13), border_radius=3)
