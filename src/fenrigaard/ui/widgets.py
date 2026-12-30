"""Small drawing helpers and the palette shared by the menu-style screens."""

from __future__ import annotations

import pygame

Color = tuple[int, int, int]

PANEL_BG: Color = (30, 35, 48)
PANEL_BORDER: Color = (58, 68, 90)
CARD_BG: Color = (40, 46, 63)
TEXT_PRIMARY: Color = (240, 244, 250)
TEXT_MUTED: Color = (156, 168, 190)
GOLD: Color = (238, 190, 76)
CYAN: Color = (90, 178, 255)
GREEN: Color = (72, 198, 108)
AMBER: Color = (228, 164, 58)
RED: Color = (224, 86, 86)
BUTTON_BG: Color = (44, 52, 72)
BUTTON_HOVER: Color = (58, 70, 96)


def font(size: int) -> pygame.font.Font:
    if not pygame.font.get_init():
        pygame.font.init()
    return pygame.font.Font(None, size)


def veil(surface: pygame.Surface, alpha: int) -> None:
    dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    dim.fill((8, 10, 16, alpha))
    surface.blit(dim, (0, 0))


def panel(surface: pygame.Surface, rect: pygame.Rect, border: Color = GOLD) -> None:
    pygame.draw.rect(surface, PANEL_BG, rect, border_radius=12)
    pygame.draw.rect(surface, border, rect, width=2, border_radius=12)


def button(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    text_font: pygame.font.Font,
    *,
    highlighted: bool,
) -> None:
    pygame.draw.rect(
        surface, BUTTON_HOVER if highlighted else BUTTON_BG, rect, border_radius=8
    )
    pygame.draw.rect(
        surface, GOLD if highlighted else PANEL_BORDER, rect, width=2, border_radius=8
    )
    text = text_font.render(label, True, TEXT_PRIMARY)
    surface.blit(text, text.get_rect(center=rect.center))


def centered(
    surface: pygame.Surface,
    text: str,
    text_font: pygame.font.Font,
    color: Color,
    midtop: tuple[int, int],
) -> None:
    image = text_font.render(text, True, color)
    surface.blit(image, image.get_rect(midtop=midtop))


def wrap_text(text: str, text_font: pygame.font.Font, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and text_font.size(f"{lines[-1]} {word}")[0] <= max_width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines
