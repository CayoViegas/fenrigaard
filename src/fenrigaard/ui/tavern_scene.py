"""Playable pygame-ce Tavern Hub scene backed by `fenrigaard.core.party.CampaignState`."""

from __future__ import annotations

from collections.abc import Callable

import pygame

from fenrigaard.core.models import Action, ActionType, Combatant, GameData, TargetSide
from fenrigaard.core.party import MAX_PARTY_SIZE, CampaignState
from fenrigaard.core.rules import Ability
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.scene_art import SceneArtProvider

Color = tuple[int, int, int]

# Cohesive dark-fantasy tabletop palette matching CombatScene
_BG_COLOR: Color = (22, 25, 34)
_PANEL_BG: Color = (31, 36, 49)
_PANEL_BORDER: Color = (58, 67, 89)
_CARD_BG: Color = (38, 44, 60)
_TEXT_PRIMARY: Color = (238, 242, 249)
_TEXT_MUTED: Color = (154, 166, 188)
_GOLD: Color = (234, 186, 74)
_CYAN: Color = (88, 174, 255)
_GREEN: Color = (68, 194, 102)
_AMBER: Color = (224, 162, 54)
_RED: Color = (224, 86, 86)
_BUTTON_BG: Color = (44, 52, 72)
_BUTTON_HOVER: Color = (58, 69, 94)
_BUTTON_SELECTED: Color = (62, 86, 128)
_BUTTON_DISABLED: Color = (32, 36, 46)

_ABILITIES: tuple[Ability, ...] = tuple(Ability)
_VISIBLE_ROSTER_SLOTS = 5
_MAX_DT = 0.1


class TavernScene:
    """Thin pygame-ce presentation scene for managing the party in the Tavern Hub."""

    def __init__(
        self,
        campaign: CampaignState,
        data: GameData,
        assets: AssetProvider,
        *,
        on_embark: Callable[[], None],
        on_new_hero: Callable[[], None],
        on_quick_skirmish: Callable[[], None] | None = None,
        on_explore: Callable[[], None] | None = None,
        scene_art: SceneArtProvider | None = None,
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        self.campaign = campaign
        self.data = data
        self.assets = assets
        self.on_embark = on_embark
        self.on_new_hero = on_new_hero
        self.on_quick_skirmish = on_quick_skirmish
        self.on_explore = on_explore
        self.scene_art = scene_art
        self.screen_size = screen_size

        self.inspected_id: str = campaign.player.id
        self.roster_scroll_offset: int = 0
        self.status_message: str = ""
        self._status_timer: float = 0.0
        self._status_color: Color = _GREEN
        self._elapsed: float = 0.0

        # Interactive rects rebuilt with layout
        self.new_hero_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.explore_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.party_card_rects: dict[str, pygame.Rect] = {}
        self.dismiss_button_rects: dict[str, pygame.Rect] = {}
        self.roster_panel_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.roster_card_rects: dict[str, pygame.Rect] = {}
        self.recruit_button_rects: dict[str, pygame.Rect] = {}
        self.roster_scroll_up_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.roster_scroll_down_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.long_rest_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.quick_skirmish_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.embark_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self._hover_pos: tuple[int, int] = (-1, -1)

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 32)
        self._font_heading = pygame.font.Font(None, 24)
        self._font_body = pygame.font.Font(None, 21)
        self._font_small = pygame.font.Font(None, 18)
        self._font_tiny = pygame.font.Font(None, 16)

        self._rebuild_layout()

    def get_inspected_combatant(self) -> Combatant:
        """Return the currently inspected hero or companion (falling back to player)."""
        for member in self.campaign.active_party:
            if member.id == self.inspected_id:
                return member
        for companion in self.campaign.tavern_companions:
            if companion.id == self.inspected_id:
                return companion
        self.inspected_id = self.campaign.player.id
        return self.campaign.player

    def set_status(self, message: str, color: Color = _GREEN, duration: float = 3.5) -> None:
        """Display a temporary feedback message in the bottom action bar."""
        self.status_message = message
        self._status_color = color
        self._status_timer = duration

    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle mouse and keyboard input for recruiting, resting, and embarking."""
        if event.type == pygame.MOUSEMOTION:
            self._hover_pos = event.pos
            return

        if event.type == pygame.MOUSEWHEEL:
            if self.roster_panel_rect.collidepoint(self._hover_pos) or self._hover_pos == (-1, -1):
                self._scroll_roster(-int(event.y))
            return

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._try_embark()
                return
            if event.key == pygame.K_UP:
                self._scroll_roster(-1)
                return
            if event.key == pygame.K_DOWN:
                self._scroll_roster(1)
                return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            self._hover_pos = pos

            if self.new_hero_button_rect.collidepoint(pos):
                self.on_new_hero()
                return

            if self.on_explore is not None and self.explore_button_rect.collidepoint(pos):
                self.on_explore()
                return

            if self.long_rest_button_rect.collidepoint(pos):
                self.campaign.long_rest()
                self.set_status("Long Rest complete! All party members restored to full HP.", _GREEN)
                return

            if self.embark_button_rect.collidepoint(pos):
                self._try_embark()
                return

            if (
                self.on_quick_skirmish is not None
                and self.quick_skirmish_button_rect.collidepoint(pos)
            ):
                self._try_quick_skirmish()
                return

            if self.roster_scroll_up_rect.collidepoint(pos):
                self._scroll_roster(-1)
                return

            if self.roster_scroll_down_rect.collidepoint(pos):
                self._scroll_roster(1)
                return

            # Dismiss buttons take priority over party card inspection clicks
            for member_id, rect in self.dismiss_button_rects.items():
                if rect.collidepoint(pos):
                    dismissed = self.campaign.dismiss_companion(member_id)
                    self.inspected_id = dismissed.id
                    self.set_status(f"{dismissed.name} returned to the Tavern.", _AMBER)
                    self._rebuild_layout()
                    return

            # Recruit buttons take priority over tavern card inspection clicks
            for comp_id, rect in self.recruit_button_rects.items():
                if rect.collidepoint(pos):
                    if len(self.campaign.active_party) >= MAX_PARTY_SIZE:
                        self.set_status(
                            f"Party is full ({MAX_PARTY_SIZE}/{MAX_PARTY_SIZE}). Dismiss someone first.",
                            _AMBER,
                        )
                    else:
                        recruited = self.campaign.recruit_companion(comp_id)
                        self.inspected_id = recruited.id
                        self.set_status(f"{recruited.name} joined your party!", _GREEN)
                        self._rebuild_layout()
                    return

            for member_id, rect in self.party_card_rects.items():
                if rect.collidepoint(pos):
                    self.inspected_id = member_id
                    return

            for comp_id, rect in self.roster_card_rects.items():
                if rect.collidepoint(pos):
                    self.inspected_id = comp_id
                    return

    def update(self, dt: float) -> None:
        """Advance hearth backdrop animation and decay transient status messages."""
        clamped_dt = max(0.0, min(float(dt), _MAX_DT))
        self._elapsed += clamped_dt
        if self._status_timer > 0.0:
            self._status_timer = max(0.0, self._status_timer - clamped_dt)
            if self._status_timer == 0.0:
                self.status_message = ""

    def render(self, surface: pygame.Surface) -> None:
        """Render the complete Tavern Hub onto `surface`."""
        if surface.get_size() != self.screen_size:
            self.screen_size = surface.get_size()
        self._rebuild_layout()

        surface.fill(_BG_COLOR)
        if self.scene_art is not None:
            self.scene_art.render_scene(
                surface,
                "tavern_hearth",
                surface.get_rect(),
                self._elapsed,
                subtle=True,
            )
        self._draw_top_bar(surface)
        self._draw_active_party_panel(surface)
        self._draw_tavern_roster_panel(surface)
        self._draw_inspector_panel(surface)
        self._draw_bottom_bar(surface)

    def _try_embark(self) -> None:
        if not self.campaign.can_embark():
            missing = MAX_PARTY_SIZE - len(self.campaign.active_party)
            self.set_status(
                f"Party must be full ({len(self.campaign.active_party)}/{MAX_PARTY_SIZE}). "
                f"Recruit {missing} more companion(s).",
                _AMBER,
            )
            return
        self.on_embark()

    def _try_quick_skirmish(self) -> None:
        if self.on_quick_skirmish is None:
            return
        if not self.campaign.can_embark():
            missing = MAX_PARTY_SIZE - len(self.campaign.active_party)
            self.set_status(
                f"Party must be full ({len(self.campaign.active_party)}/{MAX_PARTY_SIZE}). "
                f"Recruit {missing} more companion(s).",
                _AMBER,
            )
            return
        self.on_quick_skirmish()

    def _scroll_roster(self, delta: int) -> None:
        max_offset = max(0, len(self.campaign.tavern_companions) - _VISIBLE_ROSTER_SLOTS)
        self.roster_scroll_offset = max(0, min(max_offset, self.roster_scroll_offset + delta))
        self._rebuild_layout()

    def _rebuild_layout(self) -> None:
        width, height = self.screen_size
        margin = 18

        top_y = 14
        top_h = 56
        self._top_bar_rect = pygame.Rect(margin, top_y, width - margin * 2, top_h)
        self.new_hero_button_rect = pygame.Rect(
            self._top_bar_rect.right - 138, top_y + 10, 126, 36
        )
        if self.on_explore is not None:
            self.explore_button_rect = pygame.Rect(
                self.new_hero_button_rect.left - 178, top_y + 10, 166, 36
            )

        content_top = top_y + top_h + 12
        bottom_h = 62
        content_bottom = height - bottom_h - 14
        content_h = max(420, content_bottom - content_top)

        left_w = 344
        center_w = 478
        right_w = max(320, width - margin * 2 - left_w - center_w - 24)

        left_x = margin
        center_x = left_x + left_w + 12
        right_x = center_x + center_w + 12

        self._party_panel_rect = pygame.Rect(left_x, content_top, left_w, content_h)
        self.roster_panel_rect = pygame.Rect(center_x, content_top, center_w, content_h)
        self._inspector_panel_rect = pygame.Rect(right_x, content_top, right_w, content_h)

        # Active party 4 slots
        self.party_card_rects.clear()
        self.dismiss_button_rects.clear()
        slot_gap = 10
        slot_h = (content_h - 60 - slot_gap * (MAX_PARTY_SIZE - 1)) // MAX_PARTY_SIZE
        self._party_slot_rects: list[pygame.Rect] = []
        for idx in range(MAX_PARTY_SIZE):
            sy = content_top + 46 + idx * (slot_h + slot_gap)
            rect = pygame.Rect(left_x + 12, sy, left_w - 24, slot_h)
            self._party_slot_rects.append(rect)
            if idx < len(self.campaign.active_party):
                member = self.campaign.active_party[idx]
                self.party_card_rects[member.id] = rect
                if member.id != self.campaign.player.id:
                    self.dismiss_button_rects[member.id] = pygame.Rect(
                        rect.right - 84, rect.y + 8, 76, 26
                    )

        # Scrollable tavern roster
        max_offset = max(0, len(self.campaign.tavern_companions) - _VISIBLE_ROSTER_SLOTS)
        self.roster_scroll_offset = max(0, min(self.roster_scroll_offset, max_offset))

        self.roster_scroll_down_rect = pygame.Rect(center_x + center_w - 42, content_top + 10, 30, 26)
        self.roster_scroll_up_rect = pygame.Rect(center_x + center_w - 78, content_top + 10, 30, 26)

        self.roster_card_rects.clear()
        self.recruit_button_rects.clear()
        card_gap = 8
        card_h = (content_h - 64 - card_gap * (_VISIBLE_ROSTER_SLOTS - 1)) // _VISIBLE_ROSTER_SLOTS
        visible = self.campaign.tavern_companions[
            self.roster_scroll_offset : self.roster_scroll_offset + _VISIBLE_ROSTER_SLOTS
        ]
        for idx, comp in enumerate(visible):
            cy = content_top + 46 + idx * (card_h + card_gap)
            rect = pygame.Rect(center_x + 12, cy, center_w - 24, card_h)
            self.roster_card_rects[comp.id] = rect
            self.recruit_button_rects[comp.id] = pygame.Rect(
                rect.right - 96, rect.y + 10, 86, 30
            )

        # Bottom action bar
        bottom_y = height - bottom_h - 10
        self._bottom_bar_rect = pygame.Rect(margin, bottom_y, width - margin * 2, bottom_h)
        self.long_rest_button_rect = pygame.Rect(margin + 14, bottom_y + 10, 160, 42)
        self.embark_button_rect = pygame.Rect(
            self._bottom_bar_rect.right - 294, bottom_y + 9, 280, 44
        )
        if self.on_quick_skirmish is not None:
            self.quick_skirmish_button_rect = pygame.Rect(
                self.embark_button_rect.left - 182, bottom_y + 10, 170, 42
            )
        else:
            self.quick_skirmish_button_rect = pygame.Rect(0, 0, 0, 0)

    def _draw_top_bar(self, surface: pygame.Surface) -> None:
        bar = self._top_bar_rect
        pygame.draw.rect(surface, _PANEL_BG, bar, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar, width=1, border_radius=10)

        title = self._font_title.render("The Hearthstone Tavern — Party Hub", True, _GOLD)
        surface.blit(title, (bar.x + 16, bar.y + 16))

        record_text = (
            f"Victories: {self.campaign.victories}   |   Defeats: {self.campaign.defeats}"
        )
        record_surf = self._font_body.render(record_text, True, _TEXT_PRIMARY)
        record_rect = pygame.Rect(
            (self.explore_button_rect if self.on_explore else self.new_hero_button_rect).left
            - record_surf.get_width()
            - 40,
            bar.y + 12,
            record_surf.get_width() + 24,
            32,
        )
        pygame.draw.rect(surface, _CARD_BG, record_rect, border_radius=7)
        pygame.draw.rect(surface, _PANEL_BORDER, record_rect, width=1, border_radius=7)
        surface.blit(record_surf, (record_rect.x + 12, record_rect.y + 7))

        # Temporary entry to the development map
        if self.on_explore is not None:
            self._draw_top_button(surface, self.explore_button_rect, "Explore Test Map")

        # New Hero button
        self._draw_top_button(surface, self.new_hero_button_rect, "New Hero")

    def _draw_top_button(self, surface: pygame.Surface, btn: pygame.Rect, text: str) -> None:
        hovered = btn.collidepoint(self._hover_pos)
        pygame.draw.rect(surface, _BUTTON_HOVER if hovered else _BUTTON_BG, btn, border_radius=7)
        pygame.draw.rect(surface, _CYAN if hovered else _PANEL_BORDER, btn, width=1, border_radius=7)
        lbl = self._font_body.render(text, True, _TEXT_PRIMARY)
        surface.blit(lbl, (btn.centerx - lbl.get_width() // 2, btn.centery - lbl.get_height() // 2))

    def _draw_active_party_panel(self, surface: pygame.Surface) -> None:
        panel = self._party_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        count = len(self.campaign.active_party)
        hdr = self._font_heading.render(f"Active Party ({count}/{MAX_PARTY_SIZE})", True, _GOLD)
        surface.blit(hdr, (panel.x + 14, panel.y + 12))

        ready = self.campaign.can_embark()
        pill_text = "READY" if ready else f"NEED {MAX_PARTY_SIZE - count} MORE"
        pill_color = _GREEN if ready else _AMBER
        pill_surf = self._font_small.render(pill_text, True, pill_color)
        surface.blit(pill_surf, (panel.right - pill_surf.get_width() - 14, panel.y + 15))

        for idx, slot_rect in enumerate(self._party_slot_rects):
            if idx >= len(self.campaign.active_party):
                pygame.draw.rect(surface, (26, 30, 41), slot_rect, border_radius=9)
                pygame.draw.rect(surface, _PANEL_BORDER, slot_rect, width=1, border_radius=9)
                empty_surf = self._font_small.render(
                    "Empty Slot — Recruit a companion", True, _TEXT_MUTED
                )
                surface.blit(
                    empty_surf,
                    (
                        slot_rect.centerx - empty_surf.get_width() // 2,
                        slot_rect.centery - empty_surf.get_height() // 2,
                    ),
                )
                continue

            member = self.campaign.active_party[idx]
            is_selected = member.id == self.inspected_id
            is_hovered = slot_rect.collidepoint(self._hover_pos)
            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if is_hovered else _CARD_BG)
            border = _GOLD if is_selected else (_CYAN if is_hovered else _PANEL_BORDER)

            pygame.draw.rect(surface, bg, slot_rect, border_radius=9)
            pygame.draw.rect(surface, border, slot_rect, width=2 if is_selected else 1, border_radius=9)

            sprite_dim = min(58, slot_rect.height - 20)
            sprite = self.assets.get_sprite(member.sprite_id, (sprite_dim, sprite_dim))
            surface.blit(sprite, (slot_rect.x + 10, slot_rect.centery - sprite_dim // 2))

            info_x = slot_rect.x + sprite_dim + 20
            info_w = slot_rect.right - info_x - 12

            name_surf = self._font_heading.render(
                self._truncate_text(member.name, self._font_heading, info_w - 86),
                True,
                _TEXT_PRIMARY,
            )
            surface.blit(name_surf, (info_x, slot_rect.y + 10))

            race_name = self._race_name(member.race_id)
            cls_name = self._class_name(member.class_id)
            sub_surf = self._font_small.render(f"{race_name} {cls_name}", True, _CYAN)
            surface.blit(sub_surf, (info_x, slot_rect.y + 34))

            if member.id == self.campaign.player.id:
                badge = self._font_tiny.render("HERO", True, _GOLD)
                b_rect = pygame.Rect(slot_rect.right - 56, slot_rect.y + 10, 46, 20)
                pygame.draw.rect(surface, (74, 62, 26), b_rect, border_radius=5)
                surface.blit(badge, (b_rect.centerx - badge.get_width() // 2, b_rect.y + 4))
            else:
                d_rect = self.dismiss_button_rects[member.id]
                d_hover = d_rect.collidepoint(self._hover_pos)
                pygame.draw.rect(
                    surface, (112, 46, 48) if d_hover else (82, 36, 40), d_rect, border_radius=6
                )
                pygame.draw.rect(
                    surface, _RED if d_hover else (142, 68, 68), d_rect, width=1, border_radius=6
                )
                d_lbl = self._font_small.render("Dismiss", True, _TEXT_PRIMARY)
                surface.blit(
                    d_lbl,
                    (d_rect.centerx - d_lbl.get_width() // 2, d_rect.centery - d_lbl.get_height() // 2),
                )

            # HP bar & AC
            ac_surf = self._font_tiny.render(f"AC {member.ac}", True, _TEXT_MUTED)
            surface.blit(ac_surf, (slot_rect.right - ac_surf.get_width() - 12, slot_rect.bottom - 38))
            hp_rect = pygame.Rect(info_x, slot_rect.bottom - 22, info_w, 14)
            self._draw_hp_bar(surface, hp_rect, member.hp, member.max_hp)

    def _draw_tavern_roster_panel(self, surface: pygame.Surface) -> None:
        panel = self.roster_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        total = len(self.campaign.tavern_companions)
        hdr = self._font_heading.render(f"Tavern Companions ({total} available)", True, _GOLD)
        surface.blit(hdr, (panel.x + 14, panel.y + 12))

        max_offset = max(0, total - _VISIBLE_ROSTER_SLOTS)
        self._draw_scroll_button(
            surface, self.roster_scroll_up_rect, "Up", enabled=(self.roster_scroll_offset > 0)
        )
        self._draw_scroll_button(
            surface,
            self.roster_scroll_down_rect,
            "Dn",
            enabled=(self.roster_scroll_offset < max_offset),
        )

        party_full = len(self.campaign.active_party) >= MAX_PARTY_SIZE
        visible = self.campaign.tavern_companions[
            self.roster_scroll_offset : self.roster_scroll_offset + _VISIBLE_ROSTER_SLOTS
        ]

        for comp in visible:
            rect = self.roster_card_rects[comp.id]
            is_selected = comp.id == self.inspected_id
            is_hovered = rect.collidepoint(self._hover_pos)
            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if is_hovered else _CARD_BG)
            border = _GOLD if is_selected else (_CYAN if is_hovered else _PANEL_BORDER)

            pygame.draw.rect(surface, bg, rect, border_radius=9)
            pygame.draw.rect(surface, border, rect, width=2 if is_selected else 1, border_radius=9)

            sprite_dim = min(54, rect.height - 16)
            sprite = self.assets.get_sprite(comp.sprite_id, (sprite_dim, sprite_dim))
            surface.blit(sprite, (rect.x + 10, rect.centery - sprite_dim // 2))

            info_x = rect.x + sprite_dim + 18
            info_w = rect.right - info_x - 108

            name_surf = self._font_heading.render(comp.name, True, _TEXT_PRIMARY)
            surface.blit(name_surf, (info_x, rect.y + 8))

            sub = f"{self._race_name(comp.race_id)} {self._class_name(comp.class_id)}  •  HP {comp.max_hp}  AC {comp.ac}"
            sub_surf = self._font_small.render(
                self._truncate_text(sub, self._font_small, info_w + 8), True, _CYAN
            )
            surface.blit(sub_surf, (info_x, rect.y + 32))

            template = self.data.companions.get(comp.template_id or comp.id)
            greeting = f'"{template.tavern_greeting}"' if template and template.tavern_greeting else ""
            if greeting:
                g_txt = self._truncate_text(greeting, self._font_tiny, rect.right - info_x - 14)
                g_surf = self._font_tiny.render(g_txt, True, _TEXT_MUTED)
                surface.blit(g_surf, (info_x, rect.bottom - 22))

            # Recruit button
            r_rect = self.recruit_button_rects[comp.id]
            r_hover = (not party_full) and r_rect.collidepoint(self._hover_pos)
            if party_full:
                r_bg, r_border, r_fg = _BUTTON_DISABLED, _PANEL_BORDER, _TEXT_MUTED
            else:
                r_bg = (58, 128, 82) if r_hover else (44, 102, 66)
                r_border = _GOLD if r_hover else _GREEN
                r_fg = _TEXT_PRIMARY

            pygame.draw.rect(surface, r_bg, r_rect, border_radius=6)
            pygame.draw.rect(surface, r_border, r_rect, width=1, border_radius=6)
            r_lbl = self._font_small.render("Recruit", True, r_fg)
            surface.blit(
                r_lbl,
                (r_rect.centerx - r_lbl.get_width() // 2, r_rect.centery - r_lbl.get_height() // 2),
            )

        # Scroll footer indicator
        if total > 0:
            start_num = self.roster_scroll_offset + 1
            end_num = min(total, self.roster_scroll_offset + len(visible))
            foot = self._font_tiny.render(
                f"Showing {start_num}-{end_num} of {total}  (Mouse wheel or Up/Dn to scroll)",
                True,
                _TEXT_MUTED,
            )
            surface.blit(foot, (panel.centerx - foot.get_width() // 2, panel.bottom - 18))

    def _draw_inspector_panel(self, surface: pygame.Surface) -> None:
        panel = self._inspector_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        member = self.get_inspected_combatant()
        hdr = self._font_heading.render("Character Sheet", True, _GOLD)
        surface.blit(hdr, (panel.x + 14, panel.y + 12))

        in_party = any(m.id == member.id for m in self.campaign.active_party)
        tag_text = "YOUR HERO" if member.id == self.campaign.player.id else ("IN PARTY" if in_party else "IN TAVERN")
        tag_color = _GOLD if member.id == self.campaign.player.id else (_GREEN if in_party else _CYAN)
        tag_surf = self._font_tiny.render(tag_text, True, tag_color)
        surface.blit(tag_surf, (panel.right - tag_surf.get_width() - 14, panel.y + 16))

        # Large sprite & identity
        sprite = self.assets.get_sprite(member.sprite_id, (74, 74))
        surface.blit(sprite, (panel.x + 14, panel.y + 44))

        ix = panel.x + 100
        iw = panel.right - ix - 14
        name_surf = self._font_title.render(
            self._truncate_text(member.name, self._font_title, iw), True, _TEXT_PRIMARY
        )
        race_cls = f"Level {member.level} {self._race_name(member.race_id)} {self._class_name(member.class_id)}"
        sub_surf = self._font_small.render(self._truncate_text(race_cls, self._font_small, iw), True, _CYAN)
        surface.blit(name_surf, (ix, panel.y + 46))
        surface.blit(sub_surf, (ix, panel.y + 76))

        hp_rect = pygame.Rect(ix, panel.y + 98, iw - 66, 16)
        self._draw_hp_bar(surface, hp_rect, member.hp, member.max_hp)
        ac_surf = self._font_small.render(f"AC {member.ac}", True, _GOLD)
        surface.blit(ac_surf, (panel.right - ac_surf.get_width() - 14, panel.y + 98))

        # 6 Abilities (3x2 grid)
        ab_top = panel.y + 132
        ab_gap = 6
        ab_w = (panel.width - 28 - ab_gap * 2) // 3
        ab_h = 46
        for idx, ability in enumerate(_ABILITIES):
            row, col = divmod(idx, 3)
            box = pygame.Rect(
                panel.x + 14 + col * (ab_w + ab_gap),
                ab_top + row * (ab_h + ab_gap),
                ab_w,
                ab_h,
            )
            pygame.draw.rect(surface, _CARD_BG, box, border_radius=7)
            pygame.draw.rect(surface, _PANEL_BORDER, box, width=1, border_radius=7)

            score = member.abilities.score(ability)
            mod = member.abilities.modifier(ability)
            mod_color = _GREEN if mod > 0 else (_RED if mod < 0 else _TEXT_PRIMARY)
            a_lbl = self._font_tiny.render(ability.value, True, _TEXT_MUTED)
            v_lbl = self._font_body.render(f"{score} ({mod:+d})", True, mod_color)
            surface.blit(a_lbl, (box.centerx - a_lbl.get_width() // 2, box.y + 5))
            surface.blit(v_lbl, (box.centerx - v_lbl.get_width() // 2, box.y + 21))

        # Starting Actions
        act_y = ab_top + (ab_h + ab_gap) * 2 + 10
        act_hdr = self._font_body.render("Combat Actions", True, _GOLD)
        surface.blit(act_hdr, (panel.x + 14, act_y))
        act_y += 24

        for action_id in member.action_ids:
            action = self.data.actions[action_id]
            row_rect = pygame.Rect(panel.x + 14, act_y, panel.width - 28, 36)
            pygame.draw.rect(surface, _CARD_BG, row_rect, border_radius=6)
            pygame.draw.rect(surface, _PANEL_BORDER, row_rect, width=1, border_radius=6)

            a_name = self._font_small.render(action.name, True, _TEXT_PRIMARY)
            a_meta = self._font_tiny.render(self._format_action_summary(action), True, _CYAN)
            surface.blit(a_name, (row_rect.x + 10, row_rect.centery - a_name.get_height() // 2))
            surface.blit(
                a_meta,
                (row_rect.right - a_meta.get_width() - 10, row_rect.centery - a_meta.get_height() // 2),
            )
            act_y += 42

        # Bio & Tavern Greeting
        bio_y = act_y + 6
        template = self.data.companions.get(member.template_id or member.id)
        if template is not None:
            bio_hdr = self._font_body.render("Background", True, _GOLD)
            surface.blit(bio_hdr, (panel.x + 14, bio_y))
            bio_y += 22
            for line in self._wrap_text(template.bio, self._font_small, panel.width - 28)[:3]:
                surface.blit(self._font_small.render(line, True, _TEXT_PRIMARY), (panel.x + 14, bio_y))
                bio_y += 19
            if template.tavern_greeting and bio_y < panel.bottom - 26:
                bio_y += 4
                for line in self._wrap_text(
                    f'"{template.tavern_greeting}"', self._font_small, panel.width - 28
                )[:2]:
                    surface.blit(self._font_small.render(line, True, _TEXT_MUTED), (panel.x + 14, bio_y))
                    bio_y += 19
        else:
            cls = self.data.classes.get(member.class_id or "")
            race = self.data.races.get(member.race_id or "")
            summary = " ".join(
                part for part in (cls.description if cls else "", race.description if race else "") if part
            )
            bio_hdr = self._font_body.render("Hero Profile", True, _GOLD)
            surface.blit(bio_hdr, (panel.x + 14, bio_y))
            bio_y += 22
            for line in self._wrap_text(summary, self._font_small, panel.width - 28)[:4]:
                surface.blit(self._font_small.render(line, True, _TEXT_MUTED), (panel.x + 14, bio_y))
                bio_y += 19

    def _draw_bottom_bar(self, surface: pygame.Surface) -> None:
        bar = self._bottom_bar_rect
        pygame.draw.rect(surface, _PANEL_BG, bar, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar, width=1, border_radius=10)

        # Long Rest button
        rest_btn = self.long_rest_button_rect
        rest_hover = rest_btn.collidepoint(self._hover_pos)
        pygame.draw.rect(
            surface, (52, 86, 128) if rest_hover else (42, 68, 102), rest_btn, border_radius=8
        )
        pygame.draw.rect(
            surface, _CYAN if rest_hover else _PANEL_BORDER, rest_btn, width=2 if rest_hover else 1, border_radius=8
        )
        rest_lbl = self._font_heading.render("Long Rest", True, _TEXT_PRIMARY)
        surface.blit(
            rest_lbl,
            (rest_btn.centerx - rest_lbl.get_width() // 2, rest_btn.centery - rest_lbl.get_height() // 2),
        )

        # Status feedback message
        if self.status_message:
            msg_text, msg_color = self.status_message, self._status_color
        elif self.campaign.can_embark():
            msg_text = "Your 4-hero party is assembled and ready to embark!"
            msg_color = _GREEN
        else:
            missing = MAX_PARTY_SIZE - len(self.campaign.active_party)
            msg_text = f"Recruit {missing} more companion(s) from the Tavern to unlock Embark."
            msg_color = _TEXT_MUTED

        right_bound = (
            self.quick_skirmish_button_rect.left - 14
            if self.on_quick_skirmish is not None
            else self.embark_button_rect.left - 14
        )
        msg_x = rest_btn.right + 18
        max_msg_w = max(80, right_bound - msg_x)
        msg_surf = self._font_body.render(
            self._truncate_text(msg_text, self._font_body, max_msg_w), True, msg_color
        )
        surface.blit(msg_surf, (msg_x, bar.centery - msg_surf.get_height() // 2))

        can_embark = self.campaign.can_embark()

        # Optional Quick Skirmish secondary button (gated on 4/4 full party)
        if self.on_quick_skirmish is not None:
            sk_btn = self.quick_skirmish_button_rect
            sk_hover = can_embark and sk_btn.collidepoint(self._hover_pos)
            if can_embark:
                sk_bg = _BUTTON_HOVER if sk_hover else _BUTTON_BG
                sk_border = _CYAN if sk_hover else _PANEL_BORDER
                sk_fg = _TEXT_PRIMARY
            else:
                sk_bg = _BUTTON_DISABLED
                sk_border = _PANEL_BORDER
                sk_fg = _TEXT_MUTED
            pygame.draw.rect(surface, sk_bg, sk_btn, border_radius=8)
            pygame.draw.rect(surface, sk_border, sk_btn, width=2 if sk_hover else 1, border_radius=8)
            sk_lbl = self._font_body.render("Quick Skirmish", True, sk_fg)
            surface.blit(
                sk_lbl,
                (sk_btn.centerx - sk_lbl.get_width() // 2, sk_btn.centery - sk_lbl.get_height() // 2),
            )

        # Embark on Journey primary button (strictly gated on campaign.can_embark())
        embark_btn = self.embark_button_rect
        embark_hover = can_embark and embark_btn.collidepoint(self._hover_pos)

        if can_embark:
            bg = (58, 134, 84) if embark_hover else (44, 106, 68)
            border = _GOLD
            fg = _TEXT_PRIMARY
            label_text = "Embark on Journey  [Enter]"
        else:
            bg = _BUTTON_DISABLED
            border = _PANEL_BORDER
            fg = _TEXT_MUTED
            label_text = f"Need full party ({len(self.campaign.active_party)}/{MAX_PARTY_SIZE})"

        pygame.draw.rect(surface, bg, embark_btn, border_radius=8)
        pygame.draw.rect(surface, border, embark_btn, width=2 if can_embark else 1, border_radius=8)
        embark_lbl = self._font_heading.render(label_text, True, fg)
        surface.blit(
            embark_lbl,
            (
                embark_btn.centerx - embark_lbl.get_width() // 2,
                embark_btn.centery - embark_lbl.get_height() // 2,
            ),
        )

    def _draw_scroll_button(
        self, surface: pygame.Surface, rect: pygame.Rect, text: str, *, enabled: bool
    ) -> None:
        hovered = enabled and rect.collidepoint(self._hover_pos)
        bg = _BUTTON_HOVER if hovered else (_BUTTON_BG if enabled else _BUTTON_DISABLED)
        border = _CYAN if hovered else _PANEL_BORDER
        fg = _TEXT_PRIMARY if enabled else _TEXT_MUTED
        pygame.draw.rect(surface, bg, rect, border_radius=6)
        pygame.draw.rect(surface, border, rect, width=1, border_radius=6)
        lbl = self._font_tiny.render(text, True, fg)
        surface.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))

    def _draw_hp_bar(
        self, surface: pygame.Surface, rect: pygame.Rect, hp: int, max_hp: int
    ) -> None:
        pygame.draw.rect(surface, (20, 23, 32), rect, border_radius=5)
        ratio = hp / max_hp if max_hp > 0 else 0.0
        fill_w = int(rect.width * max(0.0, min(1.0, ratio)))
        if fill_w > 0:
            hp_color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
            pygame.draw.rect(
                surface,
                hp_color,
                pygame.Rect(rect.x, rect.y, fill_w, rect.height),
                border_radius=5,
            )
        pygame.draw.rect(surface, _PANEL_BORDER, rect, width=1, border_radius=5)
        hp_txt = self._font_tiny.render(f"HP {hp}/{max_hp}", True, _TEXT_PRIMARY)
        surface.blit(hp_txt, (rect.centerx - hp_txt.get_width() // 2, rect.y + 1))

    def _race_name(self, race_id: str | None) -> str:
        if race_id and race_id in self.data.races:
            return self.data.races[race_id].name
        return race_id or "Unknown"

    def _class_name(self, class_id: str | None) -> str:
        if class_id and class_id in self.data.classes:
            return self.data.classes[class_id].name
        return class_id or "Adventurer"

    def _format_action_summary(self, action: Action) -> str:
        if action.action_type is ActionType.ATTACK:
            tag = "AUTO-HIT" if action.auto_hit else (action.ability.value if action.ability else "ATK")
            return f"{tag} | {action.damage_dice}"
        if action.action_type is ActionType.HEAL:
            target = "SELF" if action.target_side is TargetSide.SELF else "ALLY"
            return f"HEAL {target} | {action.heal_dice}"
        return f"DEFEND | +{action.ac_bonus} AC"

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

    def _truncate_text(self, text: str, font: pygame.font.Font, max_width: int) -> str:
        if font.size(text)[0] <= max_width:
            return text
        ellipsis = "..."
        trimmed = text
        while trimmed and font.size(trimmed + ellipsis)[0] > max_width:
            trimmed = trimmed[:-1]
        return trimmed + ellipsis
