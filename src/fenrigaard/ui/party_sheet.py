"""Party sheet: the stats and combat actions of every member, side by side."""

from __future__ import annotations

import pygame

from fenrigaard.core.models import Action, ActionType, Combatant, GameData, TargetSide
from fenrigaard.core.party import CampaignState
from fenrigaard.core.rules import Ability
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui import widgets

_GAP = 10
_SPRITE_SIZE = 72


class PartySheet:
    """A read-only overlay; the owner decides when it is open."""

    def __init__(self, campaign: CampaignState, data: GameData, assets: AssetProvider) -> None:
        self.campaign = campaign
        self.data = data
        self.assets = assets
        self._title = widgets.font(36)
        self._name = widgets.font(28)
        self._body = widgets.font(22)
        self._small = widgets.font(19)

    def render(self, surface: pygame.Surface) -> None:
        widgets.veil(surface, 185)
        width, height = surface.get_size()
        widgets.centered(surface, "Party", self._title, widgets.GOLD, (width // 2, 16))
        widgets.centered(
            surface, "C / Esc to close", self._small, widgets.TEXT_MUTED,
            (width // 2, height - 26),
        )

        party = self.campaign.active_party
        card_width = (width - _GAP * (len(party) + 1)) // len(party)
        for index, member in enumerate(party):
            card = pygame.Rect(
                _GAP + index * (card_width + _GAP), 50, card_width, height - 84
            )
            self._draw_member(surface, card, member)

    def _draw_member(
        self, surface: pygame.Surface, card: pygame.Rect, member: Combatant
    ) -> None:
        is_leader = member.id == self.campaign.player.id
        widgets.panel(surface, card, widgets.GOLD if is_leader else widgets.PANEL_BORDER)
        sprite = self.assets.get_sprite(member.sprite_id, (_SPRITE_SIZE, _SPRITE_SIZE))
        surface.blit(sprite, (card.centerx - _SPRITE_SIZE // 2, card.y + 10))

        y = card.y + _SPRITE_SIZE + 18
        widgets.centered(surface, member.name, self._name, widgets.TEXT_PRIMARY, (card.centerx, y))
        race = self.data.races.get(member.race_id or "")
        char_class = self.data.classes.get(member.class_id or "")
        identity = " ".join(part.name for part in (race, char_class) if part is not None)
        widgets.centered(
            surface, f"Level {member.level} {identity}", self._small, widgets.CYAN,
            (card.centerx, y + 24),
        )
        ratio = member.hp / member.max_hp if member.max_hp else 0.0
        color = widgets.GREEN if ratio > 0.5 else (widgets.AMBER if ratio > 0.25 else widgets.RED)
        widgets.centered(
            surface, f"HP {member.hp}/{member.max_hp}", self._body, color,
            (card.centerx - 45, y + 46),
        )
        widgets.centered(
            surface, f"AC {member.effective_ac}", self._body, widgets.GOLD,
            (card.centerx + 55, y + 46),
        )

        y += 72
        box_width = (card.width - 28) // 3
        for index, ability in enumerate(Ability):
            row, column = divmod(index, 3)
            box = pygame.Rect(
                card.x + 10 + column * (box_width + 4), y + row * 46, box_width, 42
            )
            pygame.draw.rect(surface, widgets.CARD_BG, box, border_radius=6)
            widgets.centered(
                surface, ability.value, self._small, widgets.TEXT_MUTED, (box.centerx, box.y + 5)
            )
            value = f"{member.abilities.score(ability)} ({member.abilities.modifier(ability):+d})"
            widgets.centered(
                surface, value, self._body, widgets.TEXT_PRIMARY, (box.centerx, box.y + 22)
            )

        y += 100
        surface.blit(self._body.render("Actions", True, widgets.GOLD), (card.x + 12, y))
        y += 22
        for action_id in member.action_ids:
            action = self.data.actions[action_id]
            surface.blit(
                self._body.render(action.name, True, widgets.TEXT_PRIMARY), (card.x + 12, y)
            )
            y += 18
            surface.blit(
                self._small.render(_action_summary(action), True, widgets.CYAN), (card.x + 12, y)
            )
            y += 17
            for line in widgets.wrap_text(action.description, self._small, card.width - 24)[:2]:
                surface.blit(self._small.render(line, True, widgets.TEXT_MUTED), (card.x + 12, y))
                y += 15
            y += 8


def _action_summary(action: Action) -> str:
    if action.action_type is ActionType.HEAL:
        return f"Heal {action.heal_dice}"
    if action.damage_dice is not None:
        ability = action.ability.value if action.ability else "ATK"
        hit = "auto-hit" if action.auto_hit else ability
        return f"{action.damage_dice} damage ({hit})"
    if action.ac_bonus:
        return f"+{action.ac_bonus} AC"
    return "Self" if action.target_side is TargetSide.SELF else action.action_type.value
