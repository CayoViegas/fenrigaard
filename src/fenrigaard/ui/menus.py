"""Pause menu and journey summary, drawn over the map."""

from __future__ import annotations

import pygame

from fenrigaard.core.battle import is_death_flag
from fenrigaard.core.party import CampaignState
from fenrigaard.ui import widgets

PAUSE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("resume", "Resume"),
    ("new_hero", "New Hero"),
    ("quit", "Quit"),
)
_CONFIRM_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e)
_MAX_SUMMARY_FLAGS = 7


class PauseMenu:
    """Resume, New Hero, or Quit, by mouse or with the arrows and Enter."""

    def __init__(self, screen_size: tuple[int, int]) -> None:
        width, height = screen_size
        self.box = pygame.Rect(0, 0, 320, 260)
        self.box.center = (width // 2, height // 2)
        self.button_rects = {
            key: pygame.Rect(self.box.x + 40, self.box.y + 72 + index * 58, 240, 46)
            for index, (key, _) in enumerate(PAUSE_OPTIONS)
        }
        self.selected = 0
        self._title = widgets.font(36)
        self._body = widgets.font(28)

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Return the id of the chosen option, or None."""
        if event.type == pygame.MOUSEMOTION or (
            event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        ):
            for index, (key, _) in enumerate(PAUSE_OPTIONS):
                if self.button_rects[key].collidepoint(event.pos):
                    self.selected = index
                    return key if event.type == pygame.MOUSEBUTTONDOWN else None
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "resume"
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(PAUSE_OPTIONS)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(PAUSE_OPTIONS)
            elif event.key in _CONFIRM_KEYS:
                return PAUSE_OPTIONS[self.selected][0]
        return None

    def render(self, surface: pygame.Surface) -> None:
        widgets.veil(surface, 160)
        widgets.panel(surface, self.box)
        widgets.centered(
            surface, "Paused", self._title, widgets.GOLD, (self.box.centerx, self.box.y + 24)
        )
        for index, (key, label) in enumerate(PAUSE_OPTIONS):
            widgets.button(
                surface, self.button_rects[key], label, self._body,
                highlighted=index == self.selected,
            )


class JourneySummary:
    """What the party learned on the way to the Cavern Gate."""

    def __init__(self, campaign: CampaignState, screen_size: tuple[int, int]) -> None:
        self.campaign = campaign
        width, height = screen_size
        self.box = pygame.Rect(0, 0, 620, 390)
        self.box.center = (width // 2, height // 2)
        self.return_rect = pygame.Rect(self.box.centerx - 140, self.box.bottom - 62, 280, 44)
        self._hover: tuple[int, int] = (-1, -1)
        self._title = widgets.font(46)
        self._heading = widgets.font(26)
        self._body = widgets.font(22)

    def intel_lines(self) -> list[str]:
        """Story flags as readable lines; deaths are not something the party learned."""
        flags = sorted(f for f in self.campaign.story_flags if not is_death_flag(f))
        return [flag.replace("_", " ").title() for flag in flags[:_MAX_SUMMARY_FLAGS]]

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True once the player asks to go back to the tavern."""
        if event.type == pygame.MOUSEMOTION:
            self._hover = event.pos
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self.return_rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN:
            return event.key == pygame.K_ESCAPE or event.key in _CONFIRM_KEYS
        return False

    def render(self, surface: pygame.Surface) -> None:
        widgets.veil(surface, 190)
        box = self.box
        widgets.panel(surface, box)
        widgets.centered(
            surface, "Cavern Gate Reached!", self._title, widgets.GOLD, (box.centerx, box.y + 22)
        )
        widgets.centered(
            surface,
            "Your party has crossed the Whispering Forest and reached the cavern threshold.",
            self._body, widgets.TEXT_PRIMARY, (box.centerx, box.y + 74),
        )
        header = self._heading.render("Story Flags & Intelligence Earned:", True, widgets.CYAN)
        surface.blit(header, (box.x + 28, box.y + 114))

        lines = [(line, widgets.GREEN) for line in self.intel_lines()] or [
            ("Pressed straight through without extra intel.", widgets.TEXT_MUTED)
        ]
        for index, (text, color) in enumerate(lines):
            image = self._body.render(f"-  {text}", True, color)
            surface.blit(image, (box.x + 40, box.y + 146 + index * 24))

        widgets.button(
            surface, self.return_rect, "Return to Tavern  [Space]", self._heading,
            highlighted=self.return_rect.collidepoint(self._hover),
        )
