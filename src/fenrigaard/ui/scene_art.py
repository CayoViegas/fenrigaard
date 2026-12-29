"""Atmospheric scene art provider with disk PNG lookup and animated procedural backdrops."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import pygame

Color = tuple[int, int, int]


def _lerp_color(c1: Color, c2: Color, t: float) -> Color:
    clamped = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * clamped),
        int(c1[1] + (c2[1] - c1[1]) * clamped),
        int(c1[2] + (c2[2] - c1[2]) * clamped),
    )


def _draw_vertical_gradient(surface: pygame.Surface, top: Color, bottom: Color) -> None:
    width, height = surface.get_size()
    if height <= 1:
        surface.fill(top)
        return
    step = max(1, height // 48)
    for y in range(0, height, step):
        t = y / max(1, height - 1)
        color = _lerp_color(top, bottom, t)
        pygame.draw.rect(surface, color, pygame.Rect(0, y, width, min(step, height - y)))


class SceneArtProvider:
    """Resolve `art_id` keys to disk PNG banners or animated procedural `pygame-ce` art.

    Checks `assets/scenes/<art_id>.png` first so real illustrated scene banners can drop
    in later without modifying scene code. When no PNG exists, renders a rich layered
    procedural scene with subtle `elapsed`-driven animations.
    """

    def __init__(self, assets_dir: Path | None = None) -> None:
        self.assets_dir = Path(assets_dir) if assets_dir is not None else Path("assets")
        self.scenes_dir = self.assets_dir / "scenes"
        self._disk_cache: dict[tuple[str, tuple[int, int]], pygame.Surface | None] = {}
        self._static_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}

    def clear_cache(self) -> None:
        """Clear all cached disk and static procedural scene surfaces."""
        self._disk_cache.clear()
        self._static_cache.clear()

    def render_scene(
        self,
        surface: pygame.Surface,
        art_id: str,
        rect: pygame.Rect,
        elapsed: float = 0.0,
        *,
        subtle: bool = False,
    ) -> None:
        """Render the scene banner for `art_id` inside `rect` on `surface`."""
        if rect.width <= 0 or rect.height <= 0:
            return

        size = (rect.width, rect.height)
        disk_surf = self._get_disk_surface(art_id, size)
        prev_clip = surface.get_clip()
        surface.set_clip(rect)
        try:
            if disk_surf is not None:
                surface.blit(disk_surf, rect.topleft)
            else:
                base = self._get_static_backdrop(art_id, size)
                surface.blit(base, rect.topleft)
                self._draw_animated_overlay(surface, art_id, rect, max(0.0, float(elapsed)))

            if subtle:
                veil = pygame.Surface(size, pygame.SRCALPHA)
                veil.fill((18, 21, 30, 170))
                surface.blit(veil, rect.topleft)
        finally:
            surface.set_clip(prev_clip)

    def _get_disk_surface(
        self, art_id: str, size: tuple[int, int]
    ) -> pygame.Surface | None:
        cache_key = (art_id, size)
        if cache_key in self._disk_cache:
            return self._disk_cache[cache_key]

        image_path = self.scenes_dir / f"{art_id}.png"
        if not image_path.is_file():
            self._disk_cache[cache_key] = None
            return None

        loaded = pygame.image.load(str(image_path))
        if pygame.display.get_surface() is not None:
            loaded = loaded.convert_alpha()
        if loaded.get_size() != size:
            loaded = pygame.transform.smoothscale(loaded, size)
        self._disk_cache[cache_key] = loaded
        return loaded

    def _get_static_backdrop(self, art_id: str, size: tuple[int, int]) -> pygame.Surface:
        cache_key = (art_id, size)
        cached = self._static_cache.get(cache_key)
        if cached is not None:
            return cached

        surf = pygame.Surface(size)
        if art_id == "tavern_hearth":
            self._build_tavern_hearth_static(surf)
        elif art_id == "forest_road":
            self._build_forest_road_static(surf)
        elif art_id == "forest_shrine":
            self._build_forest_shrine_static(surf)
        elif art_id == "cavern_gate":
            self._build_cavern_gate_static(surf)
        else:
            self._build_fallback_static(surf, art_id)

        self._static_cache[cache_key] = surf
        return surf

    def _build_tavern_hearth_static(self, surface: pygame.Surface) -> None:
        w, h = surface.get_size()
        _draw_vertical_gradient(surface, (42, 26, 18), (22, 14, 12))

        # Horizontal timber ceiling beams and vertical posts
        beam_color = (56, 34, 22)
        beam_edge = (76, 48, 30)
        pygame.draw.rect(surface, beam_color, pygame.Rect(0, 0, w, max(12, h // 9)))
        pygame.draw.line(surface, beam_edge, (0, max(12, h // 9)), (w, max(12, h // 9)), 2)
        for frac in (0.12, 0.34, 0.66, 0.88):
            px = int(w * frac)
            pw = max(14, w // 48)
            pygame.draw.rect(surface, (48, 29, 19), pygame.Rect(px, 0, pw, h))
            pygame.draw.line(surface, beam_edge, (px, 0), (px, h), 1)

        # Warm wooden floor strip
        floor_y = int(h * 0.78)
        pygame.draw.rect(surface, (34, 21, 14), pygame.Rect(0, floor_y, w, h - floor_y))
        pygame.draw.line(surface, (74, 46, 28), (0, floor_y), (w, floor_y), 2)

        # Central stone hearth arch
        hearth_w = min(280, int(w * 0.28))
        hearth_h = int(h * 0.72)
        hearth_x = w // 2 - hearth_w // 2
        hearth_y = floor_y - hearth_h + 12
        stone_rect = pygame.Rect(hearth_x, hearth_y, hearth_w, hearth_h)
        pygame.draw.rect(surface, (62, 56, 54), stone_rect, border_radius=12)
        pygame.draw.rect(surface, (92, 82, 76), stone_rect, width=2, border_radius=12)

        # Mantel shelf
        mantel = pygame.Rect(hearth_x - 16, hearth_y + 18, hearth_w + 32, 12)
        pygame.draw.rect(surface, (78, 48, 28), mantel, border_radius=4)
        pygame.draw.rect(surface, (112, 72, 42), mantel, width=1, border_radius=4)

        # Recessed firebox arch
        fire_w = int(hearth_w * 0.66)
        fire_h = int(hearth_h * 0.56)
        fire_rect = pygame.Rect(
            w // 2 - fire_w // 2,
            floor_y - fire_h + 6,
            fire_w,
            fire_h,
        )
        pygame.draw.rect(surface, (20, 12, 10), fire_rect, border_radius=fire_w // 3)
        pygame.draw.rect(surface, (94, 68, 52), fire_rect, width=2, border_radius=fire_w // 3)

        # Tavern table silhouettes on left and right
        for side_x in (int(w * 0.08), int(w * 0.76)):
            tw = int(w * 0.16)
            ty = int(h * 0.66)
            pygame.draw.rect(surface, (38, 24, 16), pygame.Rect(side_x, ty, tw, 10), border_radius=3)
            pygame.draw.rect(surface, (30, 18, 12), pygame.Rect(side_x + 12, ty + 10, 8, h - ty))
            pygame.draw.rect(
                surface, (30, 18, 12), pygame.Rect(side_x + tw - 20, ty + 10, 8, h - ty)
            )

    def _build_forest_road_static(self, surface: pygame.Surface) -> None:
        w, h = surface.get_size()
        _draw_vertical_gradient(surface, (18, 28, 48), (30, 48, 52))

        # Pale moon and soft halo
        moon_pos = (int(w * 0.78), int(h * 0.24))
        halo = pygame.Surface((110, 110), pygame.SRCALPHA)
        pygame.draw.circle(halo, (186, 212, 236, 36), (55, 55), 50)
        pygame.draw.circle(halo, (216, 232, 248, 68), (55, 55), 28)
        surface.blit(halo, (moon_pos[0] - 55, moon_pos[1] - 55))
        pygame.draw.circle(surface, (232, 240, 248), moon_pos, 16)

        # Distant treeline silhouettes
        horizon_y = int(h * 0.66)
        for idx in range(0, w + 40, 34):
            tree_h = 34 + ((idx * 17) % 36)
            pts = [
                (idx, horizon_y - tree_h),
                (idx - 22, horizon_y + 6),
                (idx + 22, horizon_y + 6),
            ]
            pygame.draw.polygon(surface, (20, 34, 38), pts)

        # Midground pine silhouettes
        for idx in range(10, w + 50, 56):
            tree_h = 54 + ((idx * 23) % 44)
            base_y = horizon_y + 16
            pts = [
                (idx, base_y - tree_h),
                (idx - 30, base_y),
                (idx + 30, base_y),
            ]
            pygame.draw.polygon(surface, (15, 26, 28), pts)

        # Forest ground and winding mossy trail
        pygame.draw.rect(surface, (22, 34, 28), pygame.Rect(0, horizon_y, w, h - horizon_y))
        road_pts = [
            (int(w * 0.44), horizon_y),
            (int(w * 0.56), horizon_y),
            (int(w * 0.72), h),
            (int(w * 0.24), h),
        ]
        pygame.draw.polygon(surface, (46, 44, 38), road_pts)
        pygame.draw.polygon(surface, (66, 62, 52), road_pts, width=2)

        # Overturned merchant cart silhouette on the road
        cart_x = int(w * 0.56)
        cart_y = int(h * 0.68)
        cart_pts = [
            (cart_x - 36, cart_y + 10),
            (cart_x + 28, cart_y - 16),
            (cart_x + 42, cart_y + 6),
            (cart_x - 24, cart_y + 24),
        ]
        pygame.draw.polygon(surface, (42, 28, 20), cart_pts)
        pygame.draw.polygon(surface, (76, 52, 36), cart_pts, width=2)
        # Tilted wagon wheel
        wheel_center = (cart_x - 16, cart_y + 14)
        pygame.draw.circle(surface, (78, 56, 38), wheel_center, 15, width=3)
        for angle_deg in (0, 45, 90, 135):
            rad = math.radians(angle_deg)
            dx, dy = int(math.cos(rad) * 13), int(math.sin(rad) * 13)
            pygame.draw.line(
                surface,
                (78, 56, 38),
                (wheel_center[0] - dx, wheel_center[1] - dy),
                (wheel_center[0] + dx, wheel_center[1] + dy),
                1,
            )

    def _build_forest_shrine_static(self, surface: pygame.Surface) -> None:
        w, h = surface.get_size()
        _draw_vertical_gradient(surface, (16, 26, 42), (24, 42, 48))

        # Misty ravine cliffs on left and right
        left_cliff = [(0, int(h * 0.28)), (int(w * 0.22), int(h * 0.44)), (int(w * 0.30), h), (0, h)]
        right_cliff = [(w, int(h * 0.24)), (int(w * 0.78), int(h * 0.42)), (int(w * 0.70), h), (w, h)]
        pygame.draw.polygon(surface, (20, 30, 36), left_cliff)
        pygame.draw.polygon(surface, (20, 30, 36), right_cliff)

        # Ground moss terrace
        floor_y = int(h * 0.74)
        pygame.draw.rect(surface, (22, 38, 34), pygame.Rect(0, floor_y, w, h - floor_y))

        # Ancient moss-draped stone arch in the center
        cx = w // 2
        arch_w = min(220, int(w * 0.24))
        arch_h = int(h * 0.62)
        pillar_w = max(24, arch_w // 6)
        top_y = floor_y - arch_h + 10

        left_pillar = pygame.Rect(cx - arch_w // 2, top_y + 18, pillar_w, arch_h - 18)
        right_pillar = pygame.Rect(cx + arch_w // 2 - pillar_w, top_y + 18, pillar_w, arch_h - 18)
        lintel = pygame.Rect(cx - arch_w // 2 - 12, top_y, arch_w + 24, 24)
        altar = pygame.Rect(cx - 46, floor_y - 24, 92, 26)

        for block in (left_pillar, right_pillar, lintel, altar):
            pygame.draw.rect(surface, (58, 66, 72), block, border_radius=4)
            pygame.draw.rect(surface, (86, 98, 106), block, width=2, border_radius=4)

        # Moss patches draped over the arch
        moss_color = (42, 86, 56)
        pygame.draw.ellipse(surface, moss_color, pygame.Rect(lintel.x + 12, lintel.y - 4, 58, 16))
        pygame.draw.ellipse(surface, moss_color, pygame.Rect(lintel.right - 74, lintel.y - 3, 62, 18))
        pygame.draw.ellipse(
            surface, moss_color, pygame.Rect(left_pillar.x - 4, left_pillar.y + 22, 24, 34)
        )

    def _build_cavern_gate_static(self, surface: pygame.Surface) -> None:
        w, h = surface.get_size()
        _draw_vertical_gradient(surface, (20, 22, 32), (34, 32, 40))

        # Jagged mountain cliff wall
        cliff_pts = [
            (0, h),
            (0, int(h * 0.16)),
            (int(w * 0.16), int(h * 0.06)),
            (int(w * 0.34), int(h * 0.12)),
            (int(w * 0.50), int(h * 0.04)),
            (int(w * 0.68), int(h * 0.11)),
            (int(w * 0.86), int(h * 0.07)),
            (w, int(h * 0.18)),
            (w, h),
        ]
        pygame.draw.polygon(surface, (44, 42, 48), cliff_pts)
        pygame.draw.polygon(surface, (68, 66, 76), cliff_pts, width=2)

        # Stone floor
        floor_y = int(h * 0.80)
        pygame.draw.rect(surface, (30, 30, 36), pygame.Rect(0, floor_y, w, h - floor_y))

        # Dark cavern mouth arch
        cx = w // 2
        gate_w = min(260, int(w * 0.28))
        gate_h = int(h * 0.66)
        gate_rect = pygame.Rect(cx - gate_w // 2, floor_y - gate_h + 6, gate_w, gate_h)
        pygame.draw.rect(surface, (12, 13, 18), gate_rect, border_radius=gate_w // 3)
        pygame.draw.rect(surface, (82, 80, 90), gate_rect, width=3, border_radius=gate_w // 3)

        # Iron portcullis vertical and horizontal bars
        bar_color = (76, 82, 92)
        bar_count = 7
        for idx in range(1, bar_count):
            bx = gate_rect.x + int(gate_rect.width * idx / bar_count)
            pygame.draw.line(surface, bar_color, (bx, gate_rect.y + 12), (bx, floor_y), 3)
        for frac in (0.32, 0.56, 0.78):
            by = gate_rect.y + int(gate_rect.height * frac)
            pygame.draw.line(surface, bar_color, (gate_rect.x + 8, by), (gate_rect.right - 8, by), 3)

        # Twin wall brazier sconces flanking the gate
        for sign in (-1, 1):
            bx = cx + sign * (gate_w // 2 + 44)
            by = int(h * 0.56)
            pygame.draw.rect(surface, (64, 58, 62), pygame.Rect(bx - 12, by, 24, 14), border_radius=3)
            pygame.draw.rect(surface, (52, 48, 52), pygame.Rect(bx - 4, by + 14, 8, floor_y - by))

    def _build_fallback_static(self, surface: pygame.Surface, art_id: str) -> None:
        w, h = surface.get_size()
        digest = hashlib.sha256(art_id.encode("utf-8")).digest()
        top: Color = (18 + digest[0] % 34, 22 + digest[1] % 34, 34 + digest[2] % 44)
        bottom: Color = (28 + digest[3] % 36, 32 + digest[4] % 36, 42 + digest[5] % 44)
        _draw_vertical_gradient(surface, top, bottom)

        # Deterministic silhouette ridge
        ridge_pts = [(0, h)]
        steps = 8
        for idx in range(steps + 1):
            rx = int(w * idx / steps)
            ry = int(h * (0.48 + (digest[idx % len(digest)] / 255.0) * 0.24))
            ridge_pts.append((rx, ry))
        ridge_pts.append((w, h))
        pygame.draw.polygon(surface, (20, 24, 32), ridge_pts)

    def _draw_animated_overlay(
        self,
        surface: pygame.Surface,
        art_id: str,
        rect: pygame.Rect,
        elapsed: float,
    ) -> None:
        if art_id == "tavern_hearth":
            self._animate_tavern_hearth(surface, rect, elapsed)
        elif art_id == "forest_road":
            self._animate_forest_road(surface, rect, elapsed)
        elif art_id == "forest_shrine":
            self._animate_forest_shrine(surface, rect, elapsed)
        elif art_id == "cavern_gate":
            self._animate_cavern_gate(surface, rect, elapsed)
        else:
            self._animate_fallback_motes(surface, art_id, rect, elapsed)

    def _animate_tavern_hearth(
        self, surface: pygame.Surface, rect: pygame.Rect, elapsed: float
    ) -> None:
        cx = rect.centerx
        floor_y = rect.y + int(rect.height * 0.78)
        flicker = 0.85 + 0.15 * math.sin(elapsed * 7.5) + 0.08 * math.cos(elapsed * 13.0)

        # Warm hearth glow halo
        glow_r = max(36, int(min(rect.width, rect.height) * 0.42 * flicker))
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (242, 148, 52, 46), (glow_r, glow_r), glow_r)
        pygame.draw.circle(glow, (255, 194, 88, 72), (glow_r, glow_r), int(glow_r * 0.56))
        surface.blit(glow, (cx - glow_r, floor_y - glow_r - 12))

        # Layered flame tongues inside the firebox
        flame_h = max(18, int(rect.height * 0.22 * flicker))
        outer_pts = [
            (cx - 28, floor_y + 2),
            (cx - 12, floor_y - int(flame_h * 0.78)),
            (cx + int(4 * math.sin(elapsed * 9.0)), floor_y - flame_h),
            (cx + 16, floor_y - int(flame_h * 0.70)),
            (cx + 28, floor_y + 2),
        ]
        inner_pts = [
            (cx - 14, floor_y + 2),
            (cx + int(3 * math.cos(elapsed * 11.0)), floor_y - int(flame_h * 0.68)),
            (cx + 14, floor_y + 2),
        ]
        pygame.draw.polygon(surface, (232, 114, 38), outer_pts)
        pygame.draw.polygon(surface, (255, 212, 102), inner_pts)

        # Rising glowing embers
        for idx in range(7):
            phase = (elapsed * 0.35 + idx * 0.17) % 1.0
            ex = cx + int(math.sin(elapsed * 2.4 + idx * 1.9) * 34) + (idx - 3) * 8
            ey = floor_y - 10 - int(phase * rect.height * 0.55)
            alpha = int(220 * (1.0 - phase))
            ember = pygame.Surface((6, 6), pygame.SRCALPHA)
            pygame.draw.circle(ember, (255, 204, 112, alpha), (3, 3), 2)
            surface.blit(ember, (ex - 3, ey - 3))

    def _animate_forest_road(
        self, surface: pygame.Surface, rect: pygame.Rect, elapsed: float
    ) -> None:
        # Drifting golden-green fireflies across the forest trail
        for idx in range(10):
            base_x = rect.x + int(rect.width * ((idx * 0.11 + 0.06) % 0.92))
            base_y = rect.y + int(rect.height * (0.32 + (idx % 4) * 0.14))
            fx = base_x + int(math.sin(elapsed * (0.8 + idx * 0.12) + idx) * 26)
            fy = base_y + int(math.cos(elapsed * (1.1 + idx * 0.09) + idx * 2.0) * 12)
            pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(elapsed * 2.6 + idx * 1.3))
            glow_alpha = int(120 * pulse)
            dot = pygame.Surface((14, 14), pygame.SRCALPHA)
            pygame.draw.circle(dot, (176, 236, 128, glow_alpha), (7, 7), 6)
            pygame.draw.circle(dot, (238, 255, 196, min(255, int(240 * pulse))), (7, 7), 2)
            surface.blit(dot, (fx - 7, fy - 7))

    def _animate_forest_shrine(
        self, surface: pygame.Surface, rect: pygame.Rect, elapsed: float
    ) -> None:
        cx = rect.centerx
        floor_y = rect.y + int(rect.height * 0.74)
        arch_w = min(220, int(rect.width * 0.24))
        arch_h = int(rect.height * 0.62)
        top_y = floor_y - arch_h + 10

        pulse = 0.5 + 0.5 * math.sin(elapsed * 2.4)
        cyan_alpha = int(80 + 135 * pulse)

        # Soft cyan arcane aura behind the altar
        aura_r = max(34, int(arch_w * 0.42))
        aura = pygame.Surface((aura_r * 2, aura_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(aura, (72, 206, 244, int(36 + 38 * pulse)), (aura_r, aura_r), aura_r)
        surface.blit(aura, (cx - aura_r, floor_y - aura_r - 10))

        # Pulsing cyan runes along pillars and lintel
        rune_positions = [
            (cx - arch_w // 2 + 12, top_y + 42),
            (cx - arch_w // 2 + 12, top_y + 72),
            (cx + arch_w // 2 - 12, top_y + 42),
            (cx + arch_w // 2 - 12, top_y + 72),
            (cx - 28, top_y + 12),
            (cx, top_y + 12),
            (cx + 28, top_y + 12),
        ]
        rune_surf = pygame.Surface((12, 12), pygame.SRCALPHA)
        pygame.draw.polygon(
            rune_surf,
            (108, 232, 255, cyan_alpha),
            [(6, 1), (11, 6), (6, 11), (1, 6)],
        )
        for rx, ry in rune_positions:
            surface.blit(rune_surf, (rx - 6, ry - 6))

        # Drifting cyan mist wisps
        for idx in range(5):
            phase = (elapsed * 0.14 + idx * 0.21) % 1.0
            mx = rect.x + int(phase * rect.width)
            my = floor_y - 8 - (idx % 3) * 14
            mist = pygame.Surface((96, 18), pygame.SRCALPHA)
            pygame.draw.ellipse(mist, (132, 212, 224, 24), mist.get_rect())
            surface.blit(mist, (mx - 48, my))

    def _animate_cavern_gate(
        self, surface: pygame.Surface, rect: pygame.Rect, elapsed: float
    ) -> None:
        cx = rect.centerx
        gate_w = min(260, int(rect.width * 0.28))
        brazier_y = rect.y + int(rect.height * 0.56)

        for idx, sign in enumerate((-1, 1)):
            bx = cx + sign * (gate_w // 2 + 44)
            flicker = 0.86 + 0.14 * math.sin(elapsed * 8.2 + idx * 1.7)
            glow_r = int(42 * flicker)
            glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (244, 138, 48, 54), (glow_r, glow_r), glow_r)
            pygame.draw.circle(glow, (255, 202, 92, 92), (glow_r, glow_r), glow_r // 2)
            surface.blit(glow, (bx - glow_r, brazier_y - glow_r - 6))

            fh = int(20 * flicker)
            sway = int(3 * math.sin(elapsed * 10.5 + idx))
            pts = [(bx - 9, brazier_y), (bx + sway, brazier_y - fh), (bx + 9, brazier_y)]
            inner = [(bx - 4, brazier_y), (bx + sway // 2, brazier_y - int(fh * 0.6)), (bx + 4, brazier_y)]
            pygame.draw.polygon(surface, (238, 112, 34), pts)
            pygame.draw.polygon(surface, (255, 224, 126), inner)

    def _animate_fallback_motes(
        self, surface: pygame.Surface, art_id: str, rect: pygame.Rect, elapsed: float
    ) -> None:
        digest = hashlib.sha256(art_id.encode("utf-8")).digest()
        mote_color = (160 + digest[6] % 80, 170 + digest[7] % 80, 190 + digest[8] % 60)
        for idx in range(6):
            mx = rect.x + int(rect.width * ((idx * 0.17 + 0.08) % 0.92))
            my = rect.y + int(rect.height * (0.25 + (idx % 3) * 0.2))
            my += int(math.sin(elapsed * 1.5 + idx) * 8)
            dot = pygame.Surface((8, 8), pygame.SRCALPHA)
            pygame.draw.circle(dot, (*mote_color, 130), (4, 4), 3)
            surface.blit(dot, (mx - 4, my - 4))
