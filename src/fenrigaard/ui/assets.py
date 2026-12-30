"""Asset provider resolving sprite IDs to cached pygame-ce surfaces with geometric fallbacks."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pygame

Color = tuple[int, int, int]


@dataclass(frozen=True)
class _PlaceholderStyle:
    """Visual definition for a geometric placeholder sprite."""

    bg: Color
    accent: Color
    border: Color
    shape: str
    initials: str


_KNOWN_STYLES: dict[str, _PlaceholderStyle] = {
    "class_barbarian": _PlaceholderStyle(
        bg=(148, 52, 42),
        accent=(238, 152, 92),
        border=(232, 184, 96),
        shape="axe",
        initials="BB",
    ),
    "class_bard": _PlaceholderStyle(
        bg=(126, 48, 108),
        accent=(236, 156, 214),
        border=(238, 198, 96),
        shape="lute",
        initials="BD",
    ),
    "class_cleric": _PlaceholderStyle(
        bg=(148, 114, 42),
        accent=(246, 232, 176),
        border=(255, 244, 204),
        shape="cross",
        initials="CL",
    ),
    "class_druid": _PlaceholderStyle(
        bg=(42, 104, 58),
        accent=(146, 224, 134),
        border=(204, 222, 148),
        shape="leaf",
        initials="DR",
    ),
    "class_fighter": _PlaceholderStyle(
        bg=(48, 86, 138),
        accent=(188, 206, 228),
        border=(218, 184, 92),
        shape="shield",
        initials="FT",
    ),
    "class_monk": _PlaceholderStyle(
        bg=(164, 104, 38),
        accent=(246, 206, 128),
        border=(238, 220, 168),
        shape="ring",
        initials="MK",
    ),
    "class_paladin": _PlaceholderStyle(
        bg=(56, 98, 166),
        accent=(248, 226, 146),
        border=(252, 226, 124),
        shape="crest",
        initials="PL",
    ),
    "class_ranger": _PlaceholderStyle(
        bg=(54, 96, 62),
        accent=(196, 214, 142),
        border=(186, 164, 116),
        shape="arrow",
        initials="RN",
    ),
    "class_rogue": _PlaceholderStyle(
        bg=(36, 98, 74),
        accent=(120, 214, 166),
        border=(204, 214, 224),
        shape="diamond",
        initials="RG",
    ),
    "class_sorcerer": _PlaceholderStyle(
        bg=(146, 44, 78),
        accent=(246, 138, 92),
        border=(244, 186, 94),
        shape="flame",
        initials="SR",
    ),
    "class_warlock": _PlaceholderStyle(
        bg=(74, 38, 108),
        accent=(198, 102, 232),
        border=(162, 132, 226),
        shape="eye",
        initials="WL",
    ),
    "class_wizard": _PlaceholderStyle(
        bg=(76, 52, 138),
        accent=(166, 138, 245),
        border=(232, 194, 86),
        shape="star",
        initials="WZ",
    ),
    "enemy_goblin": _PlaceholderStyle(
        bg=(62, 112, 52),
        accent=(146, 208, 96),
        border=(206, 86, 78),
        shape="triangle",
        initials="GB",
    ),
    "enemy_skeleton": _PlaceholderStyle(
        bg=(88, 94, 108),
        accent=(228, 228, 220),
        border=(206, 86, 78),
        shape="skull",
        initials="SK",
    ),
    "enemy_orc": _PlaceholderStyle(
        bg=(118, 46, 46),
        accent=(164, 198, 112),
        border=(224, 126, 72),
        shape="hexagon",
        initials="OR",
    ),
    "enemy_bandit": _PlaceholderStyle(
        bg=(116, 72, 48),
        accent=(212, 162, 112),
        border=(206, 86, 78),
        shape="octagon",
        initials="BD",
    ),
    "enemy_giant_rat": _PlaceholderStyle(
        bg=(104, 78, 66),
        accent=(206, 148, 148),
        border=(206, 86, 78),
        shape="oval",
        initials="GR",
    ),
}

_FALLBACK_SHAPES: tuple[str, ...] = ("diamond", "hexagon", "circle", "triangle", "octagon")


def _derive_initials(sprite_id: str) -> str:
    tokens = [part for part in sprite_id.replace("-", "_").split("_") if part]
    if len(tokens) >= 2 and tokens[0] in {"class", "enemy", "npc", "item"}:
        tokens = tokens[1:]
    if not tokens:
        return "??"
    if len(tokens) == 1:
        return tokens[0][:2].upper()
    return (tokens[0][0] + tokens[1][0]).upper()


def _fallback_style(sprite_id: str) -> _PlaceholderStyle:
    digest = hashlib.sha256(sprite_id.encode("utf-8")).digest()
    bg: Color = (60 + digest[0] % 110, 60 + digest[1] % 110, 60 + digest[2] % 110)
    accent: Color = (
        min(255, bg[0] + 75),
        min(255, bg[1] + 75),
        min(255, bg[2] + 75),
    )
    border: Color = (210, 216, 226)
    shape = _FALLBACK_SHAPES[digest[3] % len(_FALLBACK_SHAPES)]
    return _PlaceholderStyle(
        bg=bg,
        accent=accent,
        border=border,
        shape=shape,
        initials=_derive_initials(sprite_id),
    )


class AssetProvider:
    """Resolve `sprite_id` keys to cached `pygame.Surface` sprites.

    Checks `assets/sprites/<sprite_id>.png` first so real artwork can drop in
    without changing scene or core code, and falls back to crisp deterministic
    geometric placeholder shapes when no image file exists.
    """

    def __init__(self, assets_dir: Path | None = None) -> None:
        self.assets_dir = Path(assets_dir) if assets_dir is not None else Path("assets")
        self.sprites_dir = self.assets_dir / "sprites"
        self.portraits_dir = self.assets_dir / "portraits"
        self._portrait_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}
        self._sprite_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}
        self._font_cache: dict[int, pygame.font.Font] = {}

    def get_sprite(self, sprite_id: str, size: tuple[int, int] = (64, 64)) -> pygame.Surface:
        """Return a cached `pygame.Surface` of exact `size` for `sprite_id`."""
        width, height = int(size[0]), int(size[1])
        if width <= 0 or height <= 0:
            raise ValueError(f"Sprite size must be positive, got {size}.")

        cache_key = (sprite_id, (width, height))
        cached = self._sprite_cache.get(cache_key)
        if cached is not None:
            return cached

        disk_surface = self._try_load_sprite_from_disk(sprite_id, (width, height))
        surface = disk_surface if disk_surface is not None else self._build_placeholder(
            sprite_id, (width, height)
        )
        self._sprite_cache[cache_key] = surface
        return surface

    def clear_cache(self) -> None:
        """Clear all cached sprite surfaces."""
        self._sprite_cache.clear()
        self._portrait_cache.clear()

    def get_portrait(self, portrait_id: str, size: tuple[int, int] = (256, 256)) -> pygame.Surface:
        """Return `assets/portraits/<portrait_id>.png` scaled to `size`, or a drawn bust."""
        cache_key = (portrait_id, size)
        cached = self._portrait_cache.get(cache_key)
        if cached is not None:
            return cached

        image_path = self.portraits_dir / f"{portrait_id}.png"
        if image_path.is_file():
            surface = self._load_scaled(image_path, size)
        else:
            surface = self._build_portrait_placeholder(portrait_id, size)
        self._portrait_cache[cache_key] = surface
        return surface

    def _build_portrait_placeholder(
        self, portrait_id: str, size: tuple[int, int]
    ) -> pygame.Surface:
        """A front-facing bust silhouette with initials, colored from the id."""
        width, height = size
        style = _fallback_style(portrait_id)
        surface = pygame.Surface(size)
        surface.fill(tuple(channel // 2 for channel in style.bg))
        shoulders = pygame.Rect(width // 8, height * 5 // 8, width * 3 // 4, height * 3 // 4)
        pygame.draw.ellipse(surface, style.bg, shoulders)
        head = pygame.Rect(0, 0, width * 2 // 5, height // 2)
        head.center = (width // 2, height * 2 // 5)
        pygame.draw.ellipse(surface, style.accent, head)
        label = self._get_font(height // 4).render(style.initials, True, style.bg)
        surface.blit(label, label.get_rect(center=head.center))
        return surface

    def _get_font(self, pixel_size: int) -> pygame.font.Font:
        if not pygame.font.get_init():
            pygame.font.init()
        clamped_size = max(10, pixel_size)
        font = self._font_cache.get(clamped_size)
        if font is None:
            font = pygame.font.Font(None, clamped_size)
            self._font_cache[clamped_size] = font
        return font

    def _try_load_sprite_from_disk(
        self, sprite_id: str, size: tuple[int, int]
    ) -> pygame.Surface | None:
        image_path = self.sprites_dir / f"{sprite_id}.png"
        if not image_path.is_file():
            return None
        return self._load_scaled(image_path, size)

    def _load_scaled(self, image_path: Path, size: tuple[int, int]) -> pygame.Surface:
        loaded = pygame.image.load(str(image_path))
        if pygame.display.get_surface() is not None:
            loaded = loaded.convert_alpha()
        if loaded.get_size() != size:
            loaded = pygame.transform.smoothscale(loaded, size)
        return loaded

    def _build_placeholder(self, sprite_id: str, size: tuple[int, int]) -> pygame.Surface:
        width, height = size
        style = _KNOWN_STYLES.get(sprite_id) or _fallback_style(sprite_id)
        surface = pygame.Surface((width, height), pygame.SRCALPHA)

        pad = max(3, min(width, height) // 12)
        rect = pygame.Rect(pad, pad, width - pad * 2, height - pad * 2)
        cx, cy = width // 2, height // 2
        rx, ry = max(4, rect.width // 2), max(4, rect.height // 2)

        # Soft rounded backdrop tile so every sprite reads clearly on dark cards.
        pygame.draw.rect(surface, (24, 28, 40, 220), surface.get_rect(), border_radius=8)
        self._draw_shape(surface, style, rect, cx, cy, rx, ry)
        pygame.draw.rect(surface, style.border, surface.get_rect(), width=2, border_radius=8)

        # Centered crisp initials badge.
        font_size = max(12, int(min(width, height) * 0.38))
        font = self._get_font(font_size)
        shadow = font.render(style.initials, True, (14, 16, 22))
        label = font.render(style.initials, True, (248, 250, 255))
        label_rect = label.get_rect(center=(cx, cy + 1))
        surface.blit(shadow, (label_rect.x + 1, label_rect.y + 1))
        surface.blit(label, label_rect)

        return surface

    def _draw_shape(
        self,
        surface: pygame.Surface,
        style: _PlaceholderStyle,
        rect: pygame.Rect,
        cx: int,
        cy: int,
        rx: int,
        ry: int,
    ) -> None:
        if style.shape == "shield":
            points = [
                (rect.left + 2, rect.top + 2),
                (rect.right - 2, rect.top + 2),
                (rect.right - 2, cy + ry // 4),
                (cx, rect.bottom - 1),
                (rect.left + 2, cy + ry // 4),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)
            pygame.draw.line(surface, style.accent, (cx, rect.top + 5), (cx, rect.bottom - 6), 2)

        elif style.shape == "star":
            outer_r = min(rx, ry)
            inner_r = max(3, outer_r // 2)
            points = [
                (cx, cy - outer_r),
                (cx + inner_r, cy - inner_r),
                (cx + outer_r, cy),
                (cx + inner_r, cy + inner_r),
                (cx, cy + outer_r),
                (cx - inner_r, cy + inner_r),
                (cx - outer_r, cy),
                (cx - inner_r, cy - inner_r),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "diamond":
            points = [(cx, rect.top), (rect.right, cy), (cx, rect.bottom), (rect.left, cy)]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "cross":
            pygame.draw.circle(surface, style.bg, (cx, cy), min(rx, ry))
            pygame.draw.circle(surface, style.accent, (cx, cy), min(rx, ry), width=2)
            arm = max(3, min(rx, ry) // 3)
            pygame.draw.rect(
                surface,
                style.accent,
                pygame.Rect(cx - arm // 2, rect.top + 5, arm, rect.height - 10),
                border_radius=2,
            )
            pygame.draw.rect(
                surface,
                style.accent,
                pygame.Rect(rect.left + 5, cy - arm // 2, rect.width - 10, arm),
                border_radius=2,
            )

        elif style.shape == "triangle":
            points = [(cx, rect.top + 2), (rect.right - 1, rect.bottom - 2), (rect.left + 1, rect.bottom - 2)]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "skull":
            head_rect = pygame.Rect(rect.left + 4, rect.top + 2, rect.width - 8, int(rect.height * 0.72))
            jaw_rect = pygame.Rect(cx - rx // 2, rect.bottom - max(8, rect.height // 3), rx, max(6, rect.height // 3))
            pygame.draw.rect(surface, style.bg, head_rect, border_radius=10)
            pygame.draw.rect(surface, style.bg, jaw_rect, border_radius=4)
            pygame.draw.rect(surface, style.accent, head_rect, width=2, border_radius=10)
            pygame.draw.rect(surface, style.accent, jaw_rect, width=2, border_radius=4)

        elif style.shape == "hexagon":
            dx = max(4, rx // 2)
            points = [
                (cx - dx, rect.top + 2),
                (cx + dx, rect.top + 2),
                (rect.right - 1, cy),
                (cx + dx, rect.bottom - 2),
                (cx - dx, rect.bottom - 2),
                (rect.left + 1, cy),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "octagon":
            inset = max(4, min(rx, ry) // 2)
            points = [
                (rect.left + inset, rect.top + 1),
                (rect.right - inset, rect.top + 1),
                (rect.right - 1, rect.top + inset),
                (rect.right - 1, rect.bottom - inset),
                (rect.right - inset, rect.bottom - 1),
                (rect.left + inset, rect.bottom - 1),
                (rect.left + 1, rect.bottom - inset),
                (rect.left + 1, rect.top + inset),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "axe":
            # Double-bit battleaxe emblem
            blade_left = [
                (rect.left + 2, rect.top + 5),
                (cx - 2, cy - ry // 3),
                (cx - 2, cy + ry // 3),
                (rect.left + 2, rect.bottom - 5),
                (rect.left + rx // 4, cy),
            ]
            blade_right = [
                (rect.right - 2, rect.top + 5),
                (cx + 2, cy - ry // 3),
                (cx + 2, cy + ry // 3),
                (rect.right - 2, rect.bottom - 5),
                (rect.right - rx // 4, cy),
            ]
            pygame.draw.polygon(surface, style.bg, blade_left)
            pygame.draw.polygon(surface, style.bg, blade_right)
            pygame.draw.polygon(surface, style.accent, blade_left, width=2)
            pygame.draw.polygon(surface, style.accent, blade_right, width=2)
            pygame.draw.line(surface, style.border, (cx, rect.top + 2), (cx, rect.bottom - 2), 3)

        elif style.shape == "lute":
            # Lyre / lute musical emblem
            body_r = max(5, int(min(rx, ry) * 0.72))
            body_cy = cy + ry // 5
            pygame.draw.circle(surface, style.bg, (cx, body_cy), body_r)
            pygame.draw.circle(surface, style.accent, (cx, body_cy), body_r, width=2)
            neck_w = max(4, rx // 3)
            neck_rect = pygame.Rect(cx - neck_w // 2, rect.top + 2, neck_w, body_cy - rect.top)
            pygame.draw.rect(surface, style.bg, neck_rect, border_radius=2)
            pygame.draw.rect(surface, style.accent, neck_rect, width=1, border_radius=2)
            pygame.draw.line(surface, style.border, (cx - 2, rect.top + 4), (cx - 2, body_cy + body_r - 4), 1)
            pygame.draw.line(surface, style.border, (cx + 2, rect.top + 4), (cx + 2, body_cy + body_r - 4), 1)

        elif style.shape == "leaf":
            # Primal leaf emblem
            points = [
                (cx, rect.top + 1),
                (rect.right - 3, cy - ry // 5),
                (rect.right - rx // 3, cy + ry // 2),
                (cx, rect.bottom - 2),
                (rect.left + rx // 3, cy + ry // 2),
                (rect.left + 3, cy - ry // 5),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)
            pygame.draw.line(surface, style.accent, (cx, rect.top + 6), (cx, rect.bottom - 3), 2)

        elif style.shape == "ring":
            # Concentric disciplined ki rings
            outer_r = min(rx, ry)
            inner_r = max(4, int(outer_r * 0.56))
            pygame.draw.circle(surface, style.bg, (cx, cy), outer_r)
            pygame.draw.circle(surface, style.accent, (cx, cy), outer_r, width=2)
            pygame.draw.circle(surface, style.border, (cx, cy), inner_r, width=2)

        elif style.shape == "crest":
            # Radiant paladin kite shield with golden sunburst bar
            points = [
                (cx, rect.top + 1),
                (rect.right - 2, rect.top + ry // 3),
                (rect.right - rx // 4, cy + ry // 3),
                (cx, rect.bottom - 1),
                (rect.left + rx // 4, cy + ry // 3),
                (rect.left + 2, rect.top + ry // 3),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)
            pygame.draw.line(surface, style.border, (cx, rect.top + 4), (cx, rect.bottom - 4), 2)
            pygame.draw.line(surface, style.border, (rect.left + 6, cy - 2), (rect.right - 6, cy - 2), 2)

        elif style.shape == "arrow":
            # Ranger fletched arrowhead chevron
            points = [
                (cx, rect.top + 1),
                (rect.right - 2, cy + ry // 4),
                (cx + rx // 3, cy + ry // 4),
                (cx + rx // 3, rect.bottom - 2),
                (cx, cy + ry // 2),
                (cx - rx // 3, rect.bottom - 2),
                (cx - rx // 3, cy + ry // 4),
                (rect.left + 2, cy + ry // 4),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "flame":
            # Sorcerer elemental flame emblem
            points = [
                (cx, rect.top + 1),
                (cx + rx // 2, cy - ry // 4),
                (rect.right - 3, cy + ry // 4),
                (cx + rx // 3, rect.bottom - 2),
                (cx, rect.bottom - 1),
                (cx - rx // 3, rect.bottom - 2),
                (rect.left + 3, cy + ry // 4),
                (cx - rx // 2, cy - ry // 4),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)

        elif style.shape == "eye":
            # Warlock eldritch eye emblem
            points = [
                (rect.left + 1, cy),
                (cx - rx // 3, rect.top + ry // 4),
                (cx, rect.top + 2),
                (cx + rx // 3, rect.top + ry // 4),
                (rect.right - 1, cy),
                (cx + rx // 3, rect.bottom - ry // 4),
                (cx, rect.bottom - 2),
                (cx - rx // 3, rect.bottom - ry // 4),
            ]
            pygame.draw.polygon(surface, style.bg, points)
            pygame.draw.polygon(surface, style.accent, points, width=2)
            iris_r = max(4, min(rx, ry) // 2)
            pygame.draw.circle(surface, style.accent, (cx, cy), iris_r, width=2)

        elif style.shape == "oval":
            oval_rect = pygame.Rect(rect.left + 1, rect.top + ry // 4, rect.width - 2, rect.height - ry // 2)
            pygame.draw.ellipse(surface, style.bg, oval_rect)
            pygame.draw.ellipse(surface, style.accent, oval_rect, width=2)

        else:
            pygame.draw.circle(surface, style.bg, (cx, cy), min(rx, ry))
            pygame.draw.circle(surface, style.accent, (cx, cy), min(rx, ry), width=2)
