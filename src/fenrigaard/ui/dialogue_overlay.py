"""Portrait dialogue drawn over the map: narrative events and plain messages.

The overlay only presents an `EventSession`; rules and state changes stay in `core`.
The owner reacts through two callbacks and resumes the overlay after a combat.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from enum import Enum, auto

import pygame

from fenrigaard.core.dice import RollMode
from fenrigaard.core.events import (
    ChoiceAvailability,
    EventResolution,
    EventSession,
    get_available_choices,
    get_check_mode,
    resolve_choice,
)
from fenrigaard.core.models import (
    CombatOutcome,
    CombatState,
    Combatant,
    EventCheck,
    GameData,
)
from fenrigaard.core.party import CampaignState
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.dice_showcase import DiceShowcase
from fenrigaard.ui.scene_art import SceneArtProvider

Color = tuple[int, int, int]

_PANEL_BG: Color = (30, 35, 48)
_PANEL_BORDER: Color = (58, 68, 90)
_TEXT_PRIMARY: Color = (240, 244, 250)
_TEXT_MUTED: Color = (156, 168, 190)
_GOLD: Color = (238, 190, 76)
_CYAN: Color = (90, 178, 255)
_GREEN: Color = (72, 198, 108)
_AMBER: Color = (228, 164, 58)
_RED: Color = (224, 86, 86)
_VIOLET: Color = (176, 132, 255)
_BUTTON_BG: Color = (44, 52, 72)
_BUTTON_HOVER: Color = (58, 70, 96)
_BUTTON_SELECTED: Color = (60, 84, 124)

_MAX_DT = 0.1
_MARGIN = 16
_PORTRAIT_SIZE = 256
_BOX_HEIGHT = 200
_LINE_HEIGHT = 28
_CARD_SIZE = (96, 136)
_CARD_GAP = 8
_CHOICE_MAX_HEIGHT = 58
_CHOICE_GAP = 6
_ADVANCE_KEYS = (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e)


class _Mode(Enum):
    CLOSED = auto()
    MESSAGE = auto()
    NODE = auto()
    OUTCOME = auto()
    COMBAT = auto()


def portrait_id_for(speaker: str) -> str:
    """File name of a speaker's portrait: "Innkeeper Martha" -> "innkeeper_martha"."""
    return re.sub(r"[^a-z0-9]+", "_", speaker.lower()).strip("_")


class DialogueOverlay:
    """Dialogue box, speaker portrait, choices, and dice over whatever is already drawn."""

    def __init__(
        self,
        campaign: CampaignState,
        data: GameData,
        assets: AssetProvider,
        scene_art: SceneArtProvider,
        *,
        on_combat: Callable[[str], None],
        on_complete: Callable[[str], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
        roll_duration: float = 0.85,
        impact_delay: float = 0.15,
    ) -> None:
        self.campaign = campaign
        self.data = data
        self.assets = assets
        self.scene_art = scene_art
        self.on_combat = on_combat
        self.on_complete = on_complete
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size

        self.session: EventSession | None = None
        self.selected_actor_id: str = campaign.player.id
        self.dice_showcase = DiceShowcase(
            roll_duration=roll_duration, impact_delay=impact_delay, require_continue=True
        )

        self.choice_rects: dict[str, pygame.Rect] = {}
        self.card_rects: dict[str, pygame.Rect] = {}
        self.continue_rect = pygame.Rect(0, 0, 0, 0)

        self._mode = _Mode.CLOSED
        self._message: tuple[str | None, str] = (None, "")
        self._resolution: EventResolution | None = None
        self._hp_before_roll: dict[str, int] = {}
        self._page = 0
        self._hover_pos: tuple[int, int] = (-1, -1)
        self._elapsed = 0.0

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_name = pygame.font.Font(None, 32)
        self._font_body = pygame.font.Font(None, 28)
        self._font_label = pygame.font.Font(None, 24)
        self._font_small = pygame.font.Font(None, 20)
        self._font_tiny = pygame.font.Font(None, 18)

    # -- public API -------------------------------------------------------

    @property
    def is_open(self) -> bool:
        """True while something is shown; the owner should then stop the map."""
        return self._mode not in (_Mode.CLOSED, _Mode.COMBAT)

    @property
    def is_waiting_combat(self) -> bool:
        return self._mode is _Mode.COMBAT

    @property
    def event_id(self) -> str | None:
        """Id of the running event, also while its combat is being fought."""
        return self.session.event.id if self.session is not None else None

    @property
    def text_box_rect(self) -> pygame.Rect:
        width, height = self.screen_size
        return pygame.Rect(
            _MARGIN, height - _MARGIN - _BOX_HEIGHT, width - _MARGIN * 2, _BOX_HEIGHT
        )

    def open_event(self, session: EventSession) -> None:
        """Start presenting `session` at its current node."""
        if session.is_complete:
            raise ValueError(f"Event '{session.event.id}' is already complete.")
        self.close()
        self.session = session
        self._enter(_Mode.NODE)

    def show_message(self, speaker: str | None, text: str) -> None:
        """Show a plain message, such as NPC small talk or a locked exit."""
        if self.session is not None:
            raise ValueError("Cannot show a message while an event is running.")
        self._message = (speaker, text)
        self._enter(_Mode.MESSAGE)

    def close(self) -> None:
        """Drop everything without callbacks; used for Game Over and new campaigns."""
        self.session = None
        self._resolution = None
        self.dice_showcase.clear()
        self._enter(_Mode.CLOSED)

    def resume_after_combat(self, combat_state: CombatState) -> None:
        """Continue the event after its fight: victory or surrender node, or end.

        A defeat just closes the overlay; `on_complete` is not called.
        """
        if self._mode is not _Mode.COMBAT or self.session is None:
            raise ValueError("No event is waiting for a combat.")
        completed = self.session.resolve_combat_return(combat_state)
        if completed:
            self._finish()
        elif combat_state.outcome is CombatOutcome.VICTORY:
            self._enter(_Mode.NODE)
        else:
            self.close()

    def visible_choices(self) -> list[ChoiceAvailability]:
        """Choices the player can pick right now (on the last page of a node)."""
        if self._mode is not _Mode.NODE or self.session is None:
            return []
        if self.session.current_node.is_terminal or not self._on_last_page():
            return []
        choices = get_available_choices(self.session.current_node, self.campaign)
        return [item for item in choices if item.available]

    def displayed_hp(self, member: Combatant) -> int:
        """HP to show for `member`: the pre-roll value until the die has settled."""
        if self.dice_showcase.is_active and not self.dice_showcase.is_impact_ready:
            return self._hp_before_roll.get(member.id, member.hp)
        return member.hp

    def selected_actor(self) -> Combatant:
        for member in self.campaign.active_party:
            if member.id == self.selected_actor_id:
                return member
        self.selected_actor_id = self.campaign.player.id
        return self.campaign.player

    # -- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle input; returns False for what the owner may still use.

        `Escape` closes a message but never abandons a running event.
        """
        if not self.is_open:
            return False
        if event.type == pygame.MOUSEMOTION:
            self._hover_pos = event.pos
            return True
        if event.type == pygame.KEYDOWN:
            return self._on_key(event.key)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._hover_pos = event.pos
            self._on_click(event.pos)
        return True

    def _on_key(self, key: int) -> bool:
        if key == pygame.K_ESCAPE:
            if self._mode is not _Mode.MESSAGE:
                return False
            self.close()
        elif self.dice_showcase.is_active:
            if key in _ADVANCE_KEYS:
                self._advance_dice()
        elif self.visible_choices():
            visible = self.visible_choices()
            if pygame.K_1 <= key <= pygame.K_9 and key - pygame.K_1 < len(visible):
                self._choose(visible[key - pygame.K_1].choice.id)
            elif key in (pygame.K_TAB, pygame.K_RIGHT, pygame.K_LEFT):
                self._cycle_actor(-1 if key == pygame.K_LEFT else 1)
        elif key in _ADVANCE_KEYS:
            self._continue()
        return True

    def _on_click(self, pos: tuple[int, int]) -> None:
        self._layout()
        if self.dice_showcase.is_active:
            if not self.dice_showcase.is_impact_ready or (
                self.dice_showcase.continue_button_rect.collidepoint(pos)
            ):
                self._advance_dice()
            return
        if self.visible_choices():
            for member_id, rect in self.card_rects.items():
                if rect.collidepoint(pos):
                    self.selected_actor_id = member_id
                    return
            for choice_id, rect in self.choice_rects.items():
                if rect.collidepoint(pos):
                    self._choose(choice_id)
                    return
        elif self.text_box_rect.collidepoint(pos):
            self._continue()

    def _cycle_actor(self, step: int) -> None:
        ids = [member.id for member in self.campaign.active_party]
        self.selected_actor_id = ids[(ids.index(self.selected_actor().id) + step) % len(ids)]

    # -- flow -------------------------------------------------------------

    def _enter(self, mode: _Mode) -> None:
        self._mode = mode
        self._page = 0
        self._layout()

    def _choose(self, choice_id: str) -> None:
        assert self.session is not None
        node = self.session.current_node
        actor = self.selected_actor()
        choice = next(item for item in node.choices if item.id == choice_id)
        mode = (
            get_check_mode(choice.check, actor, self.campaign)
            if choice.check is not None
            else RollMode.NORMAL
        )
        self._hp_before_roll = {member.id: member.hp for member in self.campaign.active_party}
        self._resolution = resolve_choice(
            self.session.event,
            node.id,
            choice_id,
            self.campaign,
            actor_id=actor.id,
            rng=self.rng,
        )
        self._enter(_Mode.OUTCOME)
        if self._resolution.check_result is not None:
            summary = ", ".join(self._resolution.applied_summary) or "Proceeding..."
            self.dice_showcase.start_skill_check(
                self._resolution.check_result,
                actor_name=actor.name,
                choice_label=choice.label,
                mode=mode,
                outcome_title=(
                    "Combat begins!" if self._resolution.combat_pool_id else summary
                ),
                outcome_detail=self._resolution.outcome.outcome_text,
            )

    def _advance_dice(self) -> None:
        self.dice_showcase.advance()
        self._layout()

    def _continue(self) -> None:
        """Next page of text, or the step that follows the last one."""
        if not self._on_last_page():
            self._page += 1
            self._layout()
        elif self._mode is _Mode.MESSAGE:
            self.close()
        elif self._mode is _Mode.OUTCOME:
            self._apply_outcome()
        elif self.session is not None:
            if self.session.advance(None):
                self._finish()

    def _apply_outcome(self) -> None:
        assert self.session is not None and self._resolution is not None
        resolution, self._resolution = self._resolution, None
        if self.session.apply(resolution):
            self._finish()
        elif resolution.combat_pool_id is not None:
            self._enter(_Mode.COMBAT)
            self.on_combat(resolution.combat_pool_id)
        else:
            self._enter(_Mode.NODE)

    def _finish(self) -> None:
        assert self.session is not None
        event_id = self.session.event.id
        # Closed first, so the callback may open the next dialogue.
        self.close()
        self.on_complete(event_id)

    def update(self, dt: float) -> None:
        dt = max(0.0, min(float(dt), _MAX_DT))
        self._elapsed += dt
        self.dice_showcase.update(dt)

    # -- layout -----------------------------------------------------------

    def _speaker(self) -> str | None:
        if self._mode is _Mode.MESSAGE:
            return self._message[0]
        return self.session.current_node.speaker if self.session is not None else None

    def _shows_outcome(self) -> bool:
        """The result of a choice is written out only after its die has been dismissed."""
        return self._mode is _Mode.OUTCOME and not self.dice_showcase.is_active

    def _text(self) -> str:
        if self._mode is _Mode.MESSAGE:
            return self._message[1]
        if self._shows_outcome() and self._resolution is not None:
            return self._resolution.outcome.outcome_text
        if self.session is not None:
            return self.session.current_node.text
        return ""

    def pages(self) -> list[list[str]]:
        """The current text wrapped and split into box-sized pages."""
        lines = _wrap_text(self._text(), self._font_body, self.text_box_rect.width - 48)
        per_page = (_BOX_HEIGHT - 46 - 42) // _LINE_HEIGHT
        return [lines[i:i + per_page] for i in range(0, len(lines), per_page)] or [[]]

    def _on_last_page(self) -> bool:
        return self._page >= len(self.pages()) - 1

    def _layout(self) -> None:
        """Rebuild the clickable rects for the current mode."""
        self.choice_rects = {}
        self.card_rects = {}
        self.continue_rect = pygame.Rect(0, 0, 0, 0)
        if self._mode in (_Mode.CLOSED, _Mode.COMBAT):
            return

        box = self.text_box_rect
        if self._mode is not _Mode.MESSAGE:
            for index, member in enumerate(self.campaign.active_party):
                x = 12 + index * (_CARD_SIZE[0] + _CARD_GAP)
                self.card_rects[member.id] = pygame.Rect((x, 12), _CARD_SIZE)

        visible = self.visible_choices()
        if not visible:
            self.continue_rect = pygame.Rect(box.right - 190, box.bottom - 40, 174, 30)
            return

        left = box.x + 8 + _PORTRAIT_SIZE + _MARGIN
        top = 12 + _CARD_SIZE[1] + 34
        bottom = box.y - 8
        count = len(visible)
        height = min(
            _CHOICE_MAX_HEIGHT, (bottom - top - _CHOICE_GAP * (count - 1)) // count
        )
        y = bottom - count * height - (count - 1) * _CHOICE_GAP
        for item in visible:
            self.choice_rects[item.choice.id] = pygame.Rect(left, y, box.right - left, height)
            y += height + _CHOICE_GAP

    # -- rendering --------------------------------------------------------

    def render(self, surface: pygame.Surface) -> None:
        """Draw over the frame already on `surface`."""
        if not self.is_open:
            return
        self.screen_size = surface.get_size()
        self._layout()
        self._draw_background(surface)
        self._draw_portrait(surface)
        self._draw_text_box(surface)
        self._draw_cards(surface)
        self._draw_choices(surface)
        if self.dice_showcase.is_active:
            _veil(surface, 175)
            panel = pygame.Rect(0, 0, 460, 344)
            panel.center = surface.get_rect().center
            self.dice_showcase.render(surface, panel, hover_pos=self._hover_pos)

    def _draw_background(self, surface: pygame.Surface) -> None:
        node = self.session.current_node if self.session is not None else None
        if node is not None and node.backdrop:
            self.scene_art.render_scene(surface, node.art_id, surface.get_rect(), self._elapsed)
            _veil(surface, 60)
        else:
            _veil(surface, 90 if self._mode is _Mode.MESSAGE else 140)

    def _draw_portrait(self, surface: pygame.Surface) -> None:
        speaker = self._speaker()
        if not speaker:
            return
        box = self.text_box_rect
        frame = pygame.Rect(box.x + 8, box.y - _PORTRAIT_SIZE - 8, _PORTRAIT_SIZE, _PORTRAIT_SIZE)
        portrait = self.assets.get_portrait(portrait_id_for(speaker), frame.size)
        surface.blit(portrait, frame)
        pygame.draw.rect(surface, _GOLD, frame.inflate(6, 6), width=3, border_radius=4)

    def _draw_text_box(self, surface: pygame.Surface) -> None:
        box = self.text_box_rect
        pygame.draw.rect(surface, _PANEL_BG, box, border_radius=12)
        pygame.draw.rect(surface, _GOLD, box, width=2, border_radius=12)

        speaker = self._speaker()
        title = self.session.current_node.title if self.session is not None else ""
        heading = speaker or title
        if heading:
            surface.blit(self._font_name.render(heading, True, _GOLD), (box.x + 24, box.y + 14))
        if speaker and title:
            label = self._font_small.render(title, True, _TEXT_MUTED)
            surface.blit(label, (box.right - label.get_width() - 24, box.y + 18))

        pages = self.pages()
        for index, line in enumerate(pages[min(self._page, len(pages) - 1)]):
            text = self._font_body.render(line, True, _TEXT_PRIMARY)
            surface.blit(text, (box.x + 24, box.y + 50 + index * _LINE_HEIGHT))

        footer_right = box.right - 16
        if self.continue_rect.width:
            button = self.continue_rect
            hovered = button.collidepoint(self._hover_pos)
            pygame.draw.rect(
                surface, _BUTTON_HOVER if hovered else _BUTTON_BG, button, border_radius=7
            )
            pygame.draw.rect(surface, _GOLD, button, width=1, border_radius=7)
            caption = "Close" if self._mode is _Mode.MESSAGE and self._on_last_page() else "Continue"
            label = self._font_label.render(f"{caption}  [Space]", True, _TEXT_PRIMARY)
            surface.blit(label, label.get_rect(center=button.center))
            footer_right = button.left - 12
        if len(pages) > 1:
            label = self._font_small.render(
                f"{self._page + 1}/{len(pages)}", True, _TEXT_MUTED
            )
            footer_right -= label.get_width()
            surface.blit(label, (footer_right, box.bottom - 32))
            footer_right -= 12

        if self._shows_outcome() and self._resolution is not None:
            x = box.x + 24
            for item in self._resolution.applied_summary:
                color = _RED if "-" in item else (_GREEN if "+" in item else _GOLD)
                chip = self._font_small.render(item, True, color)
                rect = pygame.Rect(x, box.bottom - 36, chip.get_width() + 14, 24)
                if rect.right > footer_right:
                    break
                pygame.draw.rect(surface, color, rect, width=1, border_radius=5)
                surface.blit(chip, chip.get_rect(center=rect.center))
                x = rect.right + 8

    def _preview_check(self) -> EventCheck | None:
        """The check of the hovered choice, or else of the first choice that has one."""
        visible = self.visible_choices()
        for item in visible:
            rect = self.choice_rects.get(item.choice.id)
            if rect is not None and rect.collidepoint(self._hover_pos):
                return item.choice.check
        return next((item.choice.check for item in visible if item.choice.check), None)

    def _draw_cards(self, surface: pygame.Surface) -> None:
        preview = self._preview_check()
        choosing = bool(self.choice_rects)
        for member in self.campaign.active_party:
            rect = self.card_rects.get(member.id)
            if rect is None:
                continue
            selected = choosing and member.id == self.selected_actor_id
            hovered = choosing and rect.collidepoint(self._hover_pos)
            fill = _BUTTON_SELECTED if selected else (_BUTTON_HOVER if hovered else _PANEL_BG)
            pygame.draw.rect(surface, fill, rect, border_radius=8)
            pygame.draw.rect(
                surface,
                _GOLD if selected else _PANEL_BORDER,
                rect,
                width=3 if selected else 1,
                border_radius=8,
            )
            sprite = self.assets.get_sprite(member.sprite_id, (72, 72))
            surface.blit(sprite, (rect.centerx - 36, rect.y + 4))
            name = self._font_small.render(
                _truncate(member.name, self._font_small, rect.width - 8), True, _TEXT_PRIMARY
            )
            surface.blit(name, name.get_rect(midtop=(rect.centerx, rect.y + 78)))

            bar = pygame.Rect(rect.x + 8, rect.y + 96, rect.width - 16, 15)
            shown_hp = self.displayed_hp(member)
            ratio = max(0.0, min(1.0, shown_hp / member.max_hp)) if member.max_hp else 0.0
            pygame.draw.rect(surface, (14, 16, 22), bar)
            color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
            pygame.draw.rect(surface, color, (bar.x, bar.y, int(bar.width * ratio), bar.height))
            hp = self._font_tiny.render(f"{shown_hp}/{member.max_hp}", True, _TEXT_PRIMARY)
            surface.blit(hp, hp.get_rect(center=bar.center))

            if preview is None:
                continue
            advantage = get_check_mode(preview, member, self.campaign) is RollMode.ADVANTAGE
            caption = f"{preview.ability.value} {member.abilities.modifier(preview.ability):+d}"
            label = self._font_small.render(
                f"{caption}  ADV" if advantage else caption,
                True,
                _GREEN if advantage else _TEXT_MUTED,
            )
            surface.blit(label, label.get_rect(midtop=(rect.centerx, rect.y + 116)))

    def _draw_choices(self, surface: pygame.Surface) -> None:
        if not self.choice_rects:
            return
        actor = self.selected_actor()
        top = min(rect.y for rect in self.choice_rects.values())
        left = min(rect.x for rect in self.choice_rects.values())
        header = f"Roller: {actor.name}  (click a portrait or Tab)  |  Keys 1-9 or click"
        preview = self._preview_check()
        if preview is not None:
            header += f"  |  Preview: {preview.ability.value} DC {preview.dc}"
        label = self._font_small.render(header, True, _GOLD)
        strip = label.get_rect(bottomleft=(left, top - 8))
        pygame.draw.rect(surface, _PANEL_BG, strip.inflate(16, 8), border_radius=6)
        surface.blit(label, strip)

        for index, item in enumerate(self.visible_choices(), start=1):
            choice = item.choice
            rect = self.choice_rects[choice.id]
            hovered = rect.collidepoint(self._hover_pos)
            pygame.draw.rect(
                surface, _BUTTON_HOVER if hovered else _BUTTON_BG, rect, border_radius=8
            )
            pygame.draw.rect(
                surface,
                _GOLD if hovered else _PANEL_BORDER,
                rect,
                width=2 if hovered else 1,
                border_radius=8,
            )
            two_lines = bool(choice.description) and rect.height >= 46
            label_y = rect.y + 8 if two_lines else rect.centery - 8

            tag_x = rect.right - 10
            for text, color in reversed(self._choice_tags(item, actor)):
                tag = self._font_tiny.render(text, True, color)
                tag_rect = pygame.Rect(tag_x - tag.get_width() - 10, label_y - 2, 0, 20)
                tag_rect.width = tag.get_width() + 10
                pygame.draw.rect(surface, color, tag_rect, width=1, border_radius=5)
                surface.blit(tag, tag.get_rect(center=tag_rect.center))
                tag_x = tag_rect.left - 6

            caption = _truncate(
                f"[{index}] {choice.label}", self._font_label, tag_x - rect.x - 12
            )
            surface.blit(
                self._font_label.render(caption, True, _TEXT_PRIMARY), (rect.x + 12, label_y)
            )
            if two_lines:
                description = _truncate(choice.description, self._font_small, rect.width - 24)
                surface.blit(
                    self._font_small.render(description, True, _TEXT_MUTED),
                    (rect.x + 12, rect.y + 31),
                )

    def _choice_tags(
        self, item: ChoiceAvailability, actor: Combatant
    ) -> list[tuple[str, Color]]:
        tags: list[tuple[str, Color]] = []
        choice = item.choice
        if choice.check is not None:
            tags.append((f"[{choice.check.ability.value} DC {choice.check.dc}]", _CYAN))
            if get_check_mode(choice.check, actor, self.campaign) is RollMode.ADVANTAGE:
                tags.append(("[ADV]", _GREEN))
        if item.unlocked_by_tag:
            color = _GOLD if item.unlocked_by_tag.startswith("FLAG:") else _VIOLET
            tags.append((f"[{item.unlocked_by_tag}]", color))
        if choice.outcome is not None and choice.outcome.trigger_combat_pool_id is not None:
            tags.append(("[COMBAT]", _RED))
        return tags


def _veil(surface: pygame.Surface, alpha: int) -> None:
    dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    dim.fill((8, 10, 16, alpha))
    surface.blit(dim, (0, 0))


def _wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and font.size(f"{lines[-1]} {word}")[0] <= max_width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def _truncate(text: str, font: pygame.font.Font, max_width: int) -> str:
    if font.size(text)[0] <= max_width:
        return text
    while text and font.size(text + "...")[0] > max_width:
        text = text[:-1]
    return text + "..."
