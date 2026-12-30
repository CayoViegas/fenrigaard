"""Game Over screen shown after any defeat."""

from __future__ import annotations

from collections.abc import Callable

import pygame

from fenrigaard.ui import widgets

_BACKGROUND: widgets.Color = (16, 8, 12)
_CONFIRM_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)


class GameOverScene:
    """The run is over; the only way on is a new hero."""

    handles_escape = True

    def __init__(
        self,
        *,
        on_continue: Callable[[], None],
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        self.on_continue = on_continue
        width, height = screen_size
        self.continue_rect = pygame.Rect(width // 2 - 150, height // 2 + 70, 300, 50)
        self._hover: tuple[int, int] = (-1, -1)
        self._title = widgets.font(110)
        self._body = widgets.font(30)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEMOTION:
            self._hover = event.pos
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.continue_rect.collidepoint(event.pos):
                self.on_continue()
        elif event.type == pygame.KEYDOWN and event.key in _CONFIRM_KEYS:
            self.on_continue()

    def update(self, dt: float) -> None:
        del dt

    def render(self, surface: pygame.Surface) -> None:
        surface.fill(_BACKGROUND)
        center_x, center_y = surface.get_rect().center
        widgets.centered(surface, "GAME OVER", self._title, widgets.RED, (center_x, center_y - 110))
        widgets.centered(
            surface, "Your party has fallen. Their story ends here.", self._body,
            widgets.TEXT_MUTED, (center_x, center_y - 6),
        )
        widgets.button(
            surface, self.continue_rect, "Create a New Hero  [Enter]", self._body,
            highlighted=self.continue_rect.collidepoint(self._hover),
        )
