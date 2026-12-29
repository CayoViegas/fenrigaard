"""Playable pygame-ce branching narrative event scene backed by `fenrigaard.core.events`."""

from __future__ import annotations

import random
from collections.abc import Callable

import pygame

from fenrigaard.core.dice import RollMode
from fenrigaard.core.events import (
    ChoiceAvailability,
    EventResolution,
    JourneyState,
    get_available_choices,
    get_check_mode,
    resolve_choice,
)
from fenrigaard.core.models import Combatant, EventCheck, EventChoice, GameData
from fenrigaard.core.party import CampaignState
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.dice_showcase import DiceShowcase
from fenrigaard.ui.scene_art import SceneArtProvider

Color = tuple[int, int, int]

_BG_COLOR: Color = (20, 23, 32)
_PANEL_BG: Color = (30, 35, 48)
_PANEL_BORDER: Color = (58, 68, 90)
_CARD_BG: Color = (38, 44, 60)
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


class EventScene:
    """Thin pygame-ce presentation scene for branching narrative events and skill checks."""

    def __init__(
        self,
        journey: JourneyState,
        campaign: CampaignState,
        data: GameData,
        assets: AssetProvider,
        scene_art: SceneArtProvider,
        *,
        on_trigger_combat: Callable[[str], None],
        on_return_to_tavern: Callable[[], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
        roll_duration: float = 0.85,
        impact_delay: float = 0.15,
    ) -> None:
        self.journey = journey
        self.campaign = campaign
        self.data = data
        self.assets = assets
        self.scene_art = scene_art
        self.on_trigger_combat = on_trigger_combat
        self.on_return_to_tavern = on_return_to_tavern
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size

        self.selected_actor_id: str = campaign.player.id
        self.last_outcome_text: str = ""
        self.last_applied_summary: tuple[str, ...] = ()

        self.dice_showcase = DiceShowcase(
            roll_duration=roll_duration,
            impact_delay=impact_delay,
            require_continue=True,
        )
        self._pending_resolution: EventResolution | None = None
        self._elapsed: float = 0.0
        self._hover_pos: tuple[int, int] = (-1, -1)
        self._hovered_choice_id: str | None = None

        # Interactive rects rebuilt with layout
        self.return_tavern_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.party_card_rects: dict[str, pygame.Rect] = {}
        self.choice_button_rects: dict[str, pygame.Rect] = {}
        self.continue_stage_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.summary_return_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self._top_bar_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._banner_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._narrative_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._choices_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._party_strip_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 32)
        self._font_heading = pygame.font.Font(None, 25)
        self._font_body = pygame.font.Font(None, 22)
        self._font_small = pygame.font.Font(None, 19)
        self._font_tiny = pygame.font.Font(None, 17)
        self._font_banner = pygame.font.Font(None, 46)

        self._rebuild_layout()

    def get_selected_actor(self) -> Combatant:
        """Return the currently selected party-member roller."""
        for member in self.campaign.active_party:
            if member.id == self.selected_actor_id:
                return member
        self.selected_actor_id = self.campaign.player.id
        return self.campaign.player

    def get_visible_choices(self) -> list[ChoiceAvailability]:
        """Return currently available choices on the active event node."""
        if self.journey.is_complete:
            return []
        node = self.journey.current_node(self.data)
        return [item for item in get_available_choices(node, self.campaign) if item.available]

    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle mouse and keyboard input for narrative choices, roller selection, and dice."""
        if event.type == pygame.MOUSEMOTION:
            self._hover_pos = event.pos
            self._update_hovered_choice(event.pos)
            return

        if event.type == pygame.KEYDOWN:
            if self.dice_showcase.is_active:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._advance_dice_showcase()
                return

            if self.journey.is_complete:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.on_return_to_tavern()
                return

            node = self.journey.current_node(self.data)
            if node.is_terminal or not self.get_visible_choices():
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._advance_terminal_stage()
                return

            if pygame.K_1 <= event.key <= pygame.K_9:
                idx = event.key - pygame.K_1
                visible = self.get_visible_choices()
                if 0 <= idx < len(visible):
                    self._select_choice(visible[idx].choice.id)
                return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            self._hover_pos = pos
            self._update_hovered_choice(pos)

            if self.dice_showcase.is_active:
                if self.dice_showcase.is_rolling_phase or not self.dice_showcase.is_impact_ready:
                    self._advance_dice_showcase()
                elif self.dice_showcase.continue_button_rect.collidepoint(pos):
                    self._advance_dice_showcase()
                return

            if self.journey.is_complete:
                if self.summary_return_button_rect.collidepoint(pos):
                    self.on_return_to_tavern()
                return

            if self.return_tavern_button_rect.collidepoint(pos):
                self.on_return_to_tavern()
                return

            # Party roller selection
            for member_id, rect in self.party_card_rects.items():
                if rect.collidepoint(pos):
                    self.selected_actor_id = member_id
                    return

            node = self.journey.current_node(self.data)
            if node.is_terminal or not self.get_visible_choices():
                if self.continue_stage_button_rect.collidepoint(pos):
                    self._advance_terminal_stage()
                return

            for choice_id, rect in self.choice_button_rects.items():
                if rect.collidepoint(pos):
                    self._select_choice(choice_id)
                    return

    def update(self, dt: float) -> None:
        """Advance scene art animation clock and active BG3 dice showcase."""
        clamped_dt = max(0.0, min(float(dt), _MAX_DT))
        self._elapsed += clamped_dt
        if self.dice_showcase.is_active:
            self.dice_showcase.update(clamped_dt)

    def render(self, surface: pygame.Surface) -> None:
        """Render the complete branching event scene onto `surface`."""
        if surface.get_size() != self.screen_size:
            self.screen_size = surface.get_size()
        self._rebuild_layout()

        surface.fill(_BG_COLOR)
        self._draw_top_bar(surface)
        self._draw_art_banner(surface)
        self._draw_narrative_panel(surface)
        self._draw_choices_panel(surface)
        self._draw_party_strip(surface)

        if self.dice_showcase.is_active:
            self._draw_dice_overlay(surface)
        elif self.journey.is_complete:
            self._draw_journey_summary_overlay(surface)

    def _select_choice(self, choice_id: str) -> None:
        event = self.journey.current_event(self.data)
        node = self.journey.current_node(self.data)
        actor = self.get_selected_actor()
        choice = next(c for c in node.choices if c.id == choice_id)

        resolution = resolve_choice(
            event,
            node.id,
            choice_id,
            self.campaign,
            actor_id=actor.id,
            rng=self.rng,
        )

        if resolution.check_result is not None and choice.check is not None:
            mode = get_check_mode(choice.check, actor, self.campaign)
            outcome_title = (
                "Ambush! Combat begins!"
                if resolution.combat_pool_id is not None
                else (", ".join(resolution.applied_summary) or "Proceeding...")
            )
            self._pending_resolution = resolution
            self.dice_showcase.start_skill_check(
                resolution.check_result,
                actor_name=actor.name,
                choice_label=choice.label,
                mode=mode,
                outcome_title=outcome_title,
                outcome_detail=resolution.outcome.outcome_text,
            )
        else:
            self._apply_resolution(resolution)

    def _advance_dice_showcase(self) -> None:
        dismissed = self.dice_showcase.advance()
        if dismissed and self._pending_resolution is not None:
            resolution = self._pending_resolution
            self._pending_resolution = None
            self._apply_resolution(resolution)

    def _apply_resolution(self, resolution: EventResolution) -> None:
        self.last_outcome_text = resolution.outcome.outcome_text
        self.last_applied_summary = resolution.applied_summary
        self._hovered_choice_id = None

        if resolution.combat_pool_id is not None:
            self.journey.register_combat_trigger(resolution.outcome)
            self.on_trigger_combat(resolution.combat_pool_id)
            return

        self.journey.advance_to_node_or_next_stage(resolution.next_node_id, self.data)
        self._rebuild_layout()

    def _advance_terminal_stage(self) -> None:
        self.last_outcome_text = ""
        self.last_applied_summary = ()
        self._hovered_choice_id = None
        self.journey.advance_to_node_or_next_stage(None, self.data)
        self._rebuild_layout()

    def _update_hovered_choice(self, pos: tuple[int, int]) -> None:
        self._hovered_choice_id = None
        for choice_id, rect in self.choice_button_rects.items():
            if rect.collidepoint(pos):
                self._hovered_choice_id = choice_id
                break

    def _active_preview_check(self) -> EventCheck | None:
        if self.journey.is_complete:
            return None
        visible = self.get_visible_choices()
        if self._hovered_choice_id is not None:
            for item in visible:
                if item.choice.id == self._hovered_choice_id:
                    return item.choice.check
        for item in visible:
            if item.choice.check is not None:
                return item.choice.check
        return None

    def _rebuild_layout(self) -> None:
        width, height = self.screen_size
        margin = 18

        self._top_bar_rect = pygame.Rect(margin, 12, width - margin * 2, 48)
        self.return_tavern_button_rect = pygame.Rect(
            self._top_bar_rect.right - 166, self._top_bar_rect.y + 8, 154, 32
        )

        banner_y = self._top_bar_rect.bottom + 8
        banner_h = 182
        self._banner_rect = pygame.Rect(margin, banner_y, width - margin * 2, banner_h)

        strip_h = 104
        strip_y = height - strip_h - 12
        self._party_strip_rect = pygame.Rect(margin, strip_y, width - margin * 2, strip_h)

        content_top = self._banner_rect.bottom + 10
        content_h = max(240, strip_y - content_top - 10)
        left_w = int((width - margin * 2 - 12) * 0.45)
        right_w = (width - margin * 2 - 12) - left_w

        self._narrative_rect = pygame.Rect(margin, content_top, left_w, content_h)
        self._choices_rect = pygame.Rect(
            self._narrative_rect.right + 12, content_top, right_w, content_h
        )

        # Party roller strip cards
        self.party_card_rects.clear()
        party = self.campaign.active_party
        if party:
            gap = 10
            card_top = self._party_strip_rect.y + 28
            card_h = self._party_strip_rect.height - 36
            card_w = (self._party_strip_rect.width - 24 - gap * (len(party) - 1)) // len(party)
            for idx, member in enumerate(party):
                cx = self._party_strip_rect.x + 12 + idx * (card_w + gap)
                self.party_card_rects[member.id] = pygame.Rect(cx, card_top, card_w, card_h)

        # Choice buttons or terminal Continue button
        self.choice_button_rects.clear()
        self.continue_stage_button_rect = pygame.Rect(0, 0, 0, 0)
        if not self.journey.is_complete:
            node = self.journey.current_node(self.data)
            visible = self.get_visible_choices()
            if node.is_terminal or not visible:
                btn_w = min(320, self._choices_rect.width - 36)
                btn_h = 48
                self.continue_stage_button_rect = pygame.Rect(
                    self._choices_rect.centerx - btn_w // 2,
                    self._choices_rect.bottom - btn_h - 22,
                    btn_w,
                    btn_h,
                )
            else:
                list_top = self._choices_rect.y + 42
                avail_h = self._choices_rect.height - 54
                gap = 8
                count = len(visible)
                btn_h = min(64, max(44, (avail_h - gap * (count - 1)) // max(1, count)))
                btn_w = self._choices_rect.width - 24
                for idx, item in enumerate(visible):
                    by = list_top + idx * (btn_h + gap)
                    self.choice_button_rects[item.choice.id] = pygame.Rect(
                        self._choices_rect.x + 12, by, btn_w, btn_h
                    )

        # Summary overlay Return to Tavern button
        if self.journey.is_complete:
            card_w, card_h = 620, 380
            card_x = (width - card_w) // 2
            card_y = (height - card_h) // 2
            self.summary_return_button_rect = pygame.Rect(
                card_x + card_w // 2 - 140, card_y + card_h - 62, 280, 44
            )
        else:
            self.summary_return_button_rect = pygame.Rect(0, 0, 0, 0)

    def _draw_top_bar(self, surface: pygame.Surface) -> None:
        bar = self._top_bar_rect
        pygame.draw.rect(surface, _PANEL_BG, bar, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar, width=1, border_radius=10)

        total_stages = max(1, len(self.journey.event_ids))
        stage_num = min(total_stages, self.journey.stage_index + 1)
        if self.journey.is_complete:
            stage_label = f"Stage {total_stages}/{total_stages} — Journey Complete"
        else:
            event = self.journey.current_event(self.data)
            stage_label = f"Stage {stage_num}/{total_stages} — {event.title}"

        title_surf = self._font_title.render(stage_label, True, _GOLD)
        surface.blit(title_surf, (bar.x + 14, bar.centery - title_surf.get_height() // 2))

        # Story flags count badge
        flag_count = len(self.campaign.story_flags)
        flags_text = f"Story Flags: {flag_count}"
        flags_surf = self._font_small.render(flags_text, True, _CYAN if flag_count else _TEXT_MUTED)
        pill_w = flags_surf.get_width() + 20
        pill_rect = pygame.Rect(
            self.return_tavern_button_rect.left - pill_w - 14,
            bar.y + 10,
            pill_w,
            28,
        )
        pygame.draw.rect(surface, _CARD_BG, pill_rect, border_radius=6)
        pygame.draw.rect(surface, _PANEL_BORDER, pill_rect, width=1, border_radius=6)
        surface.blit(
            flags_surf,
            (pill_rect.centerx - flags_surf.get_width() // 2, pill_rect.centery - flags_surf.get_height() // 2),
        )

        # Return to Tavern escape button
        btn = self.return_tavern_button_rect
        hovered = btn.collidepoint(self._hover_pos)
        pygame.draw.rect(surface, _BUTTON_HOVER if hovered else _BUTTON_BG, btn, border_radius=7)
        pygame.draw.rect(surface, _GOLD if hovered else _PANEL_BORDER, btn, width=1, border_radius=7)
        lbl = self._font_small.render("Return to Tavern", True, _TEXT_PRIMARY)
        surface.blit(lbl, (btn.centerx - lbl.get_width() // 2, btn.centery - lbl.get_height() // 2))

    def _draw_art_banner(self, surface: pygame.Surface) -> None:
        rect = self._banner_rect
        if self.journey.is_complete:
            art_id = "cavern_gate"
            node_title = "Cavern Gate Reached!"
            speaker: str | None = None
        else:
            node = self.journey.current_node(self.data)
            art_id = node.art_id
            node_title = node.title
            speaker = node.speaker

        self.scene_art.render_scene(surface, art_id, rect, self._elapsed)

        # Bottom gradient caption strip for crisp legibility
        caption_h = 46
        caption_bar = pygame.Surface((rect.width, caption_h), pygame.SRCALPHA)
        caption_bar.fill((12, 15, 22, 168))
        surface.blit(caption_bar, (rect.x, rect.bottom - caption_h))
        pygame.draw.rect(surface, _PANEL_BORDER, rect, width=2, border_radius=8)

        title_x = rect.x + 16
        if speaker:
            sp_surf = self._font_small.render(speaker.upper(), True, _GOLD)
            sp_rect = pygame.Rect(title_x, rect.bottom - caption_h + 10, sp_surf.get_width() + 16, 26)
            pygame.draw.rect(surface, (46, 38, 22), sp_rect, border_radius=6)
            pygame.draw.rect(surface, _GOLD, sp_rect, width=1, border_radius=6)
            surface.blit(
                sp_surf,
                (sp_rect.centerx - sp_surf.get_width() // 2, sp_rect.centery - sp_surf.get_height() // 2),
            )
            title_x = sp_rect.right + 12

        t_surf = self._font_heading.render(node_title, True, _TEXT_PRIMARY)
        surface.blit(t_surf, (title_x, rect.bottom - caption_h + 12))

    def _draw_narrative_panel(self, surface: pygame.Surface) -> None:
        panel = self._narrative_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        if self.journey.is_complete:
            hdr = self._font_heading.render("Journey Chronicle", True, _GOLD)
            surface.blit(hdr, (panel.x + 14, panel.y + 12))
            return

        node = self.journey.current_node(self.data)
        hdr_text = f"{node.speaker}:" if node.speaker else node.title
        hdr = self._font_heading.render(
            self._truncate(hdr_text, self._font_heading, panel.width - 28), True, _GOLD
        )
        surface.blit(hdr, (panel.x + 14, panel.y + 12))

        y = panel.y + 44
        max_w = panel.width - 28
        for line in self._wrap_text(node.text, self._font_body, max_w):
            if y > panel.bottom - 96:
                break
            line_surf = self._font_body.render(line, True, _TEXT_PRIMARY)
            surface.blit(line_surf, (panel.x + 14, y))
            y += 24

        # Last outcome feedback banner at bottom of narrative card
        if self.last_outcome_text or self.last_applied_summary:
            fb_h = 96 if self.last_applied_summary else 72
            fb_rect = pygame.Rect(panel.x + 12, panel.bottom - fb_h - 10, panel.width - 24, fb_h)
            pygame.draw.rect(surface, (24, 30, 42), fb_rect, border_radius=8)
            pygame.draw.rect(surface, _CYAN, fb_rect, width=1, border_radius=8)

            fy = fb_rect.y + 8
            if self.last_outcome_text:
                for line in self._wrap_text(self.last_outcome_text, self._font_small, fb_rect.width - 16)[:2]:
                    surface.blit(self._font_small.render(line, True, _TEXT_PRIMARY), (fb_rect.x + 8, fy))
                    fy += 20

            if self.last_applied_summary:
                chip_x = fb_rect.x + 8
                chip_y = fb_rect.bottom - 26
                for item in self.last_applied_summary:
                    chip_color = _RED if "-" in item else (_GREEN if "+" in item else _GOLD)
                    c_surf = self._font_tiny.render(item, True, chip_color)
                    c_rect = pygame.Rect(chip_x, chip_y, c_surf.get_width() + 12, 20)
                    if c_rect.right > fb_rect.right - 6:
                        break
                    pygame.draw.rect(surface, (34, 42, 58), c_rect, border_radius=5)
                    pygame.draw.rect(surface, chip_color, c_rect, width=1, border_radius=5)
                    surface.blit(c_surf, (c_rect.x + 6, c_rect.y + 2))
                    chip_x = c_rect.right + 6

    def _draw_choices_panel(self, surface: pygame.Surface) -> None:
        panel = self._choices_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        if self.journey.is_complete:
            return

        node = self.journey.current_node(self.data)
        visible = self.get_visible_choices()
        actor = self.get_selected_actor()

        if node.is_terminal or not visible:
            hdr = self._font_heading.render("Stage Complete", True, _GOLD)
            surface.blit(hdr, (panel.x + 14, panel.y + 12))

            prompt_text = (
                "Your party stands before the Cavern Gate. Proceed to review your journey."
                if self.journey.stage_index >= len(self.journey.event_ids) - 1
                else "Ready to press onward to the next stage of the Whispering Forest?"
            )
            y = panel.y + 54
            for line in self._wrap_text(prompt_text, self._font_body, panel.width - 28):
                surface.blit(self._font_body.render(line, True, _TEXT_MUTED), (panel.x + 14, y))
                y += 24

            btn = self.continue_stage_button_rect
            hovered = btn.collidepoint(self._hover_pos)
            pygame.draw.rect(
                surface, (58, 134, 84) if hovered else (44, 106, 68), btn, border_radius=9
            )
            pygame.draw.rect(surface, _GOLD, btn, width=2, border_radius=9)
            is_last = self.journey.stage_index >= len(self.journey.event_ids) - 1
            btn_text = "Complete Journey  [Space]" if is_last else "Continue Journey  [Space]"
            lbl = self._font_heading.render(btn_text, True, _TEXT_PRIMARY)
            surface.blit(lbl, (btn.centerx - lbl.get_width() // 2, btn.centery - lbl.get_height() // 2))
            return

        hdr = self._font_heading.render(f"Choices  (Roller: {actor.name})", True, _GOLD)
        surface.blit(hdr, (panel.x + 14, panel.y + 12))
        hint = self._font_tiny.render("Keys 1-9 or Click", True, _TEXT_MUTED)
        surface.blit(hint, (panel.right - hint.get_width() - 14, panel.y + 16))

        for idx, item in enumerate(visible, start=1):
            choice = item.choice
            rect = self.choice_button_rects.get(choice.id)
            if rect is None:
                continue
            hovered = rect.collidepoint(self._hover_pos)
            bg = _BUTTON_HOVER if hovered else _BUTTON_BG
            border = _GOLD if hovered else _PANEL_BORDER
            pygame.draw.rect(surface, bg, rect, border_radius=8)
            pygame.draw.rect(surface, border, rect, width=2 if hovered else 1, border_radius=8)

            tags = self._choice_tags(item, actor)
            tag_x = rect.right - 10
            for tag_text, tag_color in reversed(tags):
                t_surf = self._font_tiny.render(tag_text, True, tag_color)
                t_w = t_surf.get_width() + 10
                t_rect = pygame.Rect(tag_x - t_w, rect.y + 7, t_w, 20)
                pygame.draw.rect(surface, (24, 29, 42), t_rect, border_radius=5)
                pygame.draw.rect(surface, tag_color, t_rect, width=1, border_radius=5)
                surface.blit(t_surf, (t_rect.x + 5, t_rect.y + 2))
                tag_x = t_rect.left - 6

            label_max_w = max(120, tag_x - (rect.x + 12))
            lbl_text = self._truncate(f"[{idx}] {choice.label}", self._font_body, label_max_w)
            surface.blit(self._font_body.render(lbl_text, True, _TEXT_PRIMARY), (rect.x + 12, rect.y + 7))

            if choice.description and rect.height >= 48:
                desc_text = self._truncate(choice.description, self._font_small, rect.width - 24)
                surface.blit(
                    self._font_small.render(desc_text, True, _TEXT_MUTED),
                    (rect.x + 12, rect.y + 30),
                )

    def _draw_party_strip(self, surface: pygame.Surface) -> None:
        strip = self._party_strip_rect
        pygame.draw.rect(surface, _PANEL_BG, strip, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, strip, width=1, border_radius=10)

        preview_check = self._active_preview_check()
        if preview_check is not None:
            hdr_text = f"Select Party Roller  (Previewing {preview_check.ability.value} DC {preview_check.dc})"
        else:
            hdr_text = "Select Party Roller"
        surface.blit(self._font_small.render(hdr_text, True, _GOLD), (strip.x + 12, strip.y + 6))

        for member in self.campaign.active_party:
            rect = self.party_card_rects.get(member.id)
            if rect is None:
                continue
            is_selected = member.id == self.selected_actor_id
            hovered = rect.collidepoint(self._hover_pos)
            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if hovered else _CARD_BG)
            border = _GOLD if is_selected else (_CYAN if hovered else _PANEL_BORDER)
            pygame.draw.rect(surface, bg, rect, border_radius=8)
            pygame.draw.rect(surface, border, rect, width=2 if is_selected else 1, border_radius=8)

            sprite_dim = min(50, rect.height - 14)
            sprite = self.assets.get_sprite(member.sprite_id, (sprite_dim, sprite_dim))
            surface.blit(sprite, (rect.x + 8, rect.centery - sprite_dim // 2))

            ix = rect.x + sprite_dim + 16
            iw = rect.right - ix - 8
            name_surf = self._font_body.render(
                self._truncate(member.name, self._font_body, iw - 64), True, _TEXT_PRIMARY
            )
            surface.blit(name_surf, (ix, rect.y + 6))

            cls_name = (
                self.data.classes[member.class_id].name
                if member.class_id and member.class_id in self.data.classes
                else "Hero"
            )
            surface.blit(self._font_tiny.render(cls_name, True, _TEXT_MUTED), (ix, rect.y + 27))

            # Ability modifier & ADV badge for previewed check
            if preview_check is not None:
                mod = member.abilities.modifier(preview_check.ability)
                mode = get_check_mode(preview_check, member, self.campaign)
                mod_txt = f"{preview_check.ability.value} {mod:+d}"
                mod_color = _GREEN if mod > 0 else (_RED if mod < 0 else _TEXT_PRIMARY)
                mod_surf = self._font_small.render(mod_txt, True, mod_color)
                surface.blit(mod_surf, (rect.right - mod_surf.get_width() - 8, rect.y + 6))
                if mode is RollMode.ADVANTAGE:
                    adv_surf = self._font_tiny.render("ADV", True, _GOLD)
                    adv_rect = pygame.Rect(rect.right - adv_surf.get_width() - 16, rect.y + 26, adv_surf.get_width() + 10, 18)
                    pygame.draw.rect(surface, (46, 76, 44), adv_rect, border_radius=4)
                    pygame.draw.rect(surface, _GREEN, adv_rect, width=1, border_radius=4)
                    surface.blit(adv_surf, (adv_rect.x + 5, adv_rect.y + 1))

            # Compact HP bar
            hp_rect = pygame.Rect(ix, rect.bottom - 18, iw, 12)
            pygame.draw.rect(surface, (20, 23, 32), hp_rect, border_radius=4)
            ratio = member.hp / member.max_hp if member.max_hp > 0 else 0.0
            fill_w = int(hp_rect.width * max(0.0, min(1.0, ratio)))
            if fill_w > 0:
                hp_color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
                pygame.draw.rect(
                    surface, hp_color, pygame.Rect(hp_rect.x, hp_rect.y, fill_w, hp_rect.height), border_radius=4
                )
            hp_lbl = self._font_tiny.render(f"{member.hp}/{member.max_hp}", True, _TEXT_PRIMARY)
            surface.blit(hp_lbl, (hp_rect.centerx - hp_lbl.get_width() // 2, hp_rect.y - 1))

    def _draw_dice_overlay(self, surface: pygame.Surface) -> None:
        w, h = self.screen_size
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((8, 10, 16, 175))
        surface.blit(dim, (0, 0))

        panel_w, panel_h = 460, 344
        panel_rect = pygame.Rect((w - panel_w) // 2, (h - panel_h) // 2, panel_w, panel_h)
        self.dice_showcase.render(surface, panel_rect, hover_pos=self._hover_pos)

    def _draw_journey_summary_overlay(self, surface: pygame.Surface) -> None:
        w, h = self.screen_size
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((8, 10, 16, 190))
        surface.blit(dim, (0, 0))

        card_w, card_h = 620, 380
        card = pygame.Rect((w - card_w) // 2, (h - card_h) // 2, card_w, card_h)
        pygame.draw.rect(surface, (28, 33, 46), card, border_radius=14)
        pygame.draw.rect(surface, _GOLD, card, width=3, border_radius=14)

        title = self._font_banner.render("Cavern Gate Reached!", True, _GOLD)
        surface.blit(title, (card.centerx - title.get_width() // 2, card.y + 22))

        sub = self._font_body.render(
            "Your party has crossed the Whispering Forest and reached the cavern threshold.",
            True,
            _TEXT_PRIMARY,
        )
        surface.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 74))

        flags_hdr = self._font_heading.render("Story Flags & Intelligence Earned:", True, _CYAN)
        surface.blit(flags_hdr, (card.x + 28, card.y + 114))

        y = card.y + 148
        if self.campaign.story_flags:
            sorted_flags = sorted(self.campaign.story_flags)
            for flag in sorted_flags[:7]:
                pretty = f"•  {flag.replace('_', ' ').title()}"
                surface.blit(self._font_body.render(pretty, True, _GREEN), (card.x + 40, y))
                y += 24
        else:
            surface.blit(
                self._font_body.render("•  Pressed straight through without extra intel.", True, _TEXT_MUTED),
                (card.x + 40, y),
            )

        btn = self.summary_return_button_rect
        hovered = btn.collidepoint(self._hover_pos)
        pygame.draw.rect(surface, (58, 134, 84) if hovered else (44, 106, 68), btn, border_radius=9)
        pygame.draw.rect(surface, _GOLD, btn, width=2, border_radius=9)
        lbl = self._font_heading.render("Return to Tavern  [Space]", True, _TEXT_PRIMARY)
        surface.blit(lbl, (btn.centerx - lbl.get_width() // 2, btn.centery - lbl.get_height() // 2))

    def _choice_tags(
        self, item: ChoiceAvailability, actor: Combatant
    ) -> list[tuple[str, Color]]:
        tags: list[tuple[str, Color]] = []
        choice: EventChoice = item.choice
        if choice.check is not None:
            tags.append((f"[{choice.check.ability.value} DC {choice.check.dc}]", _CYAN))
            if get_check_mode(choice.check, actor, self.campaign) is RollMode.ADVANTAGE:
                tags.append(("[ADV]", _GREEN))
        if item.unlocked_by_tag:
            tag_color = _GOLD if item.unlocked_by_tag.startswith("FLAG:") else _VIOLET
            tags.append((f"[{item.unlocked_by_tag}]", tag_color))
        if choice.outcome is not None and choice.outcome.trigger_combat_pool_id is not None:
            tags.append(("[COMBAT]", _RED))
        return tags

    def _wrap_text(self, text: str, font: pygame.font.Font, max_width: int) -> list[str]:
        words = text.split()
        if not words:
            return [""]
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _truncate(self, text: str, font: pygame.font.Font, max_width: int) -> str:
        if font.size(text)[0] <= max_width:
            return text
        ellipsis = "..."
        trimmed = text
        while trimmed and font.size(trimmed + ellipsis)[0] > max_width:
            trimmed = trimmed[:-1]
        return trimmed + ellipsis
