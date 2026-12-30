"""Playable pygame-ce combat arena scene backed by `fenrigaard.core.combat`."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, replace

import pygame

from fenrigaard.core.combat import (
    build_starter_party,
    choose_enemy_action,
    get_active_combatant,
    get_valid_targets,
    perform_action,
    roll_encounter,
    start_combat,
)
from fenrigaard.core.models import (
    Action,
    ActionType,
    Combatant,
    CombatEvent,
    CombatOutcome,
    CombatState,
    GameData,
    TargetSide,
)
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.dice_showcase import DiceShowcase, FloatingPopup

Color = tuple[int, int, int]

# Cohesive dark-fantasy tabletop palette
_BG_COLOR: Color = (22, 25, 34)
_PANEL_BG: Color = (31, 36, 49)
_PANEL_BORDER: Color = (58, 67, 89)
_CARD_BG: Color = (38, 44, 60)
_CARD_DEFEATED_BG: Color = (28, 30, 38)
_TEXT_PRIMARY: Color = (238, 242, 249)
_TEXT_MUTED: Color = (154, 166, 188)
_GOLD: Color = (234, 186, 74)
_CYAN: Color = (88, 174, 255)
_GREEN: Color = (68, 194, 102)
_AMBER: Color = (224, 162, 54)
_RED: Color = (224, 86, 86)
_PARTY_ACCENT: Color = (76, 146, 232)
_ENEMY_ACCENT: Color = (212, 82, 82)
_BUTTON_BG: Color = (44, 52, 72)
_BUTTON_HOVER: Color = (58, 69, 94)
_BUTTON_SELECTED: Color = (62, 86, 128)

_MAX_DT = 0.1
_FLASH_DURATION = 0.48


@dataclass(frozen=True)
class _DisplaySnapshot:
    """Pre-action combatant visual snapshot held until the dice roll settles."""

    hp: int
    max_hp: int
    ac: int
    temp_ac_bonus: int
    is_alive: bool

    @property
    def effective_ac(self) -> int:
        """Return base AC plus temporary defensive bonus from snapshot."""
        return self.ac + self.temp_ac_bonus


class CombatScene:
    """Thin pygame-ce presentation scene for turn-based D&D 5e skirmishes."""

    def __init__(
        self,
        data: GameData,
        assets: AssetProvider,
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
        enemy_turn_delay: float = 1.0,
        roll_duration: float = 0.85,
        impact_delay: float = 0.22,
        party: list[Combatant] | None = None,
        on_return_to_tavern: Callable[[CombatState], None] | None = None,
        encounter_pool_id: str | None = None,
        return_button_label: str = "Return to Tavern",
        allow_restart: bool = True,
    ) -> None:
        self.data = data
        self.assets = assets
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size
        self.enemy_turn_delay = max(0.05, enemy_turn_delay)
        self.on_return_to_tavern = on_return_to_tavern
        self.encounter_pool_id = encounter_pool_id
        self.return_button_label = return_button_label
        # A campaign fight cannot be rerolled, and Escape must not quit the game mid-event.
        self.allow_restart = allow_restart
        self.handles_escape = not allow_restart
        self._party_template: list[Combatant] | None = (
            [replace(member, temp_ac_bonus=0) for member in party]
            if party is not None
            else None
        )

        self.state: CombatState
        self.selected_action_id: str | None = None
        self.enemy_turn_timer: float = 0.0
        self.card_rects: dict[str, pygame.Rect] = {}
        self.action_button_rects: dict[str, pygame.Rect] = {}
        self.restart_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.return_tavern_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.log_panel_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self.dice_showcase = DiceShowcase(
            roll_duration=roll_duration,
            impact_delay=impact_delay,
            require_continue=True,
        )
        self.popups: list[FloatingPopup] = []
        self.log_scroll_offset: int = 0

        self._hover_pos: tuple[int, int] = (-1, -1)
        self._flash_timers: dict[str, tuple[float, Color]] = {}
        self._display_snapshots: dict[str, _DisplaySnapshot] | None = None
        self._visible_log_limit: int | None = None
        self._pending_feedback_events: list[CombatEvent] = []
        self._impact_resolved: bool = True

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 32)
        self._font_heading = pygame.font.Font(None, 26)
        self._font_body = pygame.font.Font(None, 22)
        self._font_log = pygame.font.Font(None, 23)
        self._font_small = pygame.font.Font(None, 19)
        self._font_popup = pygame.font.Font(None, 34)
        self._font_banner = pygame.font.Font(None, 52)

        self.start_new_fight(party=party)

    def start_new_fight(
        self,
        pool_id: str | None = None,
        *,
        party: list[Combatant] | None = None,
    ) -> None:
        """Roll a fresh randomized encounter and reset all UI selection state."""
        if party is not None:
            active_party = [replace(member, temp_ac_bonus=0) for member in party]
        elif self._party_template is not None:
            active_party = [
                replace(member, hp=member.max_hp, temp_ac_bonus=0)
                for member in self._party_template
            ]
        else:
            active_party = build_starter_party(self.data)
        effective_pool_id = pool_id if pool_id is not None else self.encounter_pool_id
        enemies = roll_encounter(self.data, self.rng, pool_id=effective_pool_id)
        surrender_enemy_id = (
            self.data.encounters[effective_pool_id].surrender_enemy_id
            if effective_pool_id is not None and effective_pool_id in self.data.encounters
            else None
        )
        self.state = start_combat(
            active_party,
            enemies,
            self.data,
            self.rng,
            surrender_enemy_id=surrender_enemy_id,
        )
        self.enemy_turn_timer = 0.0
        self.log_scroll_offset = 0
        self._flash_timers.clear()
        self.popups.clear()
        self.dice_showcase.clear()
        self._display_snapshots = None
        self._visible_log_limit = None
        self._pending_feedback_events.clear()
        self._impact_resolved = True
        self._sync_default_selection()
        self._rebuild_layout()

    @property
    def is_impact_resolved(self) -> bool:
        """Return True when card/log consequences for the latest roll have been revealed."""
        return self._impact_resolved

    def get_display_hp(self, combatant_id: str) -> int:
        """Return the currently displayed HP for `combatant_id` (respecting pre-impact hold)."""
        if self._display_snapshots is not None and combatant_id in self._display_snapshots:
            return self._display_snapshots[combatant_id].hp
        return self.state.combatants[combatant_id].hp

    @property
    def active_combatant(self) -> Combatant:
        """Return the currently active combatant from `CombatState`."""
        return get_active_combatant(self.state)

    @property
    def is_player_turn(self) -> bool:
        """Return True when combat is ongoing and a party member is active."""
        return (
            self.state.outcome is CombatOutcome.ONGOING
            and self.active_combatant.team == "party"
        )

    def get_selected_action(self) -> Action | None:
        """Return the currently selected `Action`, if any."""
        if self.selected_action_id is None:
            return None
        return self.data.actions.get(self.selected_action_id)

    def get_current_valid_targets(self) -> list[Combatant]:
        """Return valid targets for the active player and selected action."""
        if not self.is_player_turn or self.dice_showcase.is_active:
            return []
        action = self.get_selected_action()
        if action is None:
            return []
        return get_valid_targets(self.state, self.active_combatant, action)

    def get_default_target(self) -> Combatant | None:
        """Choose the default target for Enter/Space confirmation."""
        targets = self.get_current_valid_targets()
        if not targets:
            return None
        action = self.get_selected_action()
        if action is not None and action.action_type is ActionType.HEAL:
            return min(targets, key=lambda c: (c.hp / c.max_hp, c.hp))
        return targets[0]

    def handle_event(self, event: pygame.event.Event) -> None:
        """Translate pygame input events into high-level combat intents."""
        if event.type == pygame.MOUSEMOTION:
            self._hover_pos = event.pos
            return

        if event.type == pygame.MOUSEWHEEL:
            if self.log_panel_rect.collidepoint(self._hover_pos) or self._hover_pos == (-1, -1):
                self.log_scroll_offset = max(0, self.log_scroll_offset + int(event.y))
            return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r and self.allow_restart:
                self.start_new_fight()
                return

            if self.dice_showcase.is_active:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.dice_showcase.advance()
                    self._sync_pending_impact()
                return

            if not self.is_player_turn:
                return

            if pygame.K_1 <= event.key <= pygame.K_9:
                index = event.key - pygame.K_1
                action_ids = self.active_combatant.action_ids
                if 0 <= index < len(action_ids):
                    self.selected_action_id = action_ids[index]
                return

            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                default_target = self.get_default_target()
                if self.selected_action_id is not None and default_target is not None:
                    self._execute_action(self.selected_action_id, default_target.id)
                return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            self._hover_pos = pos

            if self.dice_showcase.is_active:
                if self.dice_showcase.is_rolling_phase or not self.dice_showcase.is_impact_ready:
                    self.dice_showcase.advance()
                    self._sync_pending_impact()
                elif self.dice_showcase.continue_button_rect.collidepoint(pos):
                    self.dice_showcase.advance()
                    self._sync_pending_impact()
                return

            if self.state.outcome is not CombatOutcome.ONGOING:
                if (
                    self.on_return_to_tavern is not None
                    and self.return_tavern_button_rect.collidepoint(pos)
                ):
                    self.on_return_to_tavern(self.state)
                    return
                if self.restart_button_rect.collidepoint(pos):
                    self.start_new_fight()
                    return

            if not self.is_player_turn:
                return

            for action_id, rect in self.action_button_rects.items():
                if rect.collidepoint(pos):
                    action = self.data.actions[action_id]
                    if (
                        self.selected_action_id == action_id
                        and action.target_side is TargetSide.SELF
                    ):
                        self._execute_action(action_id, self.active_combatant.id)
                    else:
                        self.selected_action_id = action_id
                    return

            valid_target_ids = {c.id for c in self.get_current_valid_targets()}
            if self.selected_action_id is not None:
                for combatant_id, rect in self.card_rects.items():
                    if combatant_id in valid_target_ids and rect.collidepoint(pos):
                        self._execute_action(self.selected_action_id, combatant_id)
                        return

    def update(self, dt: float) -> None:
        """Advance dice showcase, floating popups, flashes, and enemy turn pacing."""
        clamped_dt = max(0.0, min(float(dt), _MAX_DT))

        # Decay visual hit/heal flashes.
        expired: list[str] = []
        for cid, (remaining, color) in self._flash_timers.items():
            updated = remaining - clamped_dt
            if updated <= 0.0:
                expired.append(cid)
            else:
                self._flash_timers[cid] = (updated, color)
        for cid in expired:
            del self._flash_timers[cid]

        # Advance floating consequence popups.
        for popup in self.popups:
            popup.update(clamped_dt)
        self.popups = [p for p in self.popups if not p.is_expired]

        # Advance center BG3-style dice showcase; pause next turns while active.
        if self.dice_showcase.is_active:
            self.dice_showcase.update(clamped_dt)
            self._sync_pending_impact()
            return

        self._sync_pending_impact()

        if self.state.outcome is not CombatOutcome.ONGOING:
            return

        if self.active_combatant.team == "enemy":
            self.enemy_turn_timer += clamped_dt
            if self.enemy_turn_timer >= self.enemy_turn_delay:
                self.enemy_turn_timer = 0.0
                action_id, target_id = choose_enemy_action(self.state, self.data, self.rng)
                self._execute_action(action_id, target_id)

    def render(self, surface: pygame.Surface) -> None:
        """Render the complete combat arena HUD onto `surface`."""
        if surface.get_size() != self.screen_size:
            self.screen_size = surface.get_size()
        self._rebuild_layout()

        surface.fill(_BG_COLOR)
        self._draw_initiative_bar(surface)
        self._draw_combatant_columns(surface)
        self._draw_center_area(surface)
        self._draw_action_panel(surface)
        self._draw_combat_log(surface)

        # Render floating damage/heal/miss popups over cards
        for popup in self.popups:
            popup.render(surface, self._font_popup)

        if self.state.outcome is not CombatOutcome.ONGOING and not self.dice_showcase.is_active:
            self._draw_outcome_banner(surface)

    def _execute_action(self, action_id: str, target_id: str) -> None:
        actor = self.active_combatant
        target = self.state.combatants[target_id]
        action = self.data.actions[action_id]
        target_ac = target.effective_ac

        # Snapshot visual state & log before mutation so cards don't spoil the roll while spinning.
        self._display_snapshots = {
            cid: _DisplaySnapshot(
                hp=c.hp,
                max_hp=c.max_hp,
                ac=c.ac,
                temp_ac_bonus=c.temp_ac_bonus,
                is_alive=c.is_alive,
            )
            for cid, c in self.state.combatants.items()
        }
        self._visible_log_limit = len(self.state.log)

        events = perform_action(self.state, action_id, target_id, self.data, self.rng)

        self.dice_showcase.start(
            events,
            actor_name=actor.name,
            target_name=target.name,
            action_name=action.name,
            target_ac=target_ac,
        )
        self._pending_feedback_events = list(events)
        self._impact_resolved = False
        self._sync_pending_impact()

        self.enemy_turn_timer = 0.0
        self.log_scroll_offset = 0
        self._sync_default_selection()

    def _sync_pending_impact(self) -> None:
        if self._impact_resolved:
            return
        if not self.dice_showcase.is_active or self.dice_showcase.is_impact_ready:
            self._impact_resolved = True
            self._display_snapshots = None
            self._visible_log_limit = None
            pending = self._pending_feedback_events
            self._pending_feedback_events = []
            self._spawn_feedback_for_events(pending)

    def _spawn_feedback_for_events(self, events: list[CombatEvent]) -> None:
        for ev in events:
            if ev.target_id is None:
                continue
            card = self.card_rects.get(ev.target_id)
            cx = float(card.centerx) if card is not None else self.screen_size[0] / 2.0
            cy = float(card.centery) if card is not None else self.screen_size[1] / 2.0

            if ev.event_type == "attack_crit":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _GOLD)
                self.popups.append(FloatingPopup(f"CRIT -{ev.amount}!", _GOLD, cx, cy - 8))
            elif ev.event_type == "attack_hit":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _RED)
                self.popups.append(FloatingPopup(f"-{ev.amount} DMG", _RED, cx, cy - 8))
            elif ev.event_type == "attack_miss":
                self.popups.append(FloatingPopup("MISS", _TEXT_MUTED, cx, cy - 8))
            elif ev.event_type == "heal":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _GREEN)
                self.popups.append(FloatingPopup(f"+{ev.amount} HP", _GREEN, cx, cy - 8))
            elif ev.event_type == "defend":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _CYAN)
                self.popups.append(FloatingPopup(f"+{ev.amount} AC", _CYAN, cx, cy - 8))
            elif ev.event_type == "defeated":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _RED)
                self.popups.append(
                    FloatingPopup("DEFEATED!", _RED, cx, cy + 20, duration=2.2)
                )
            elif ev.event_type == "enemy_surrender":
                self._flash_timers[ev.target_id] = (_FLASH_DURATION, _GOLD)
                self.popups.append(
                    FloatingPopup("SURRENDERED!", _GOLD, cx, cy + 20, duration=2.4)
                )

    def _sync_default_selection(self) -> None:
        if self.is_player_turn and self.active_combatant.action_ids:
            self.selected_action_id = self.active_combatant.action_ids[0]
        else:
            self.selected_action_id = None

    def _party_combatants(self) -> list[Combatant]:
        return [c for c in self.state.combatants.values() if c.team == "party"]

    def _enemy_combatants(self) -> list[Combatant]:
        return [c for c in self.state.combatants.values() if c.team == "enemy"]

    def _rebuild_layout(self) -> None:
        width, height = self.screen_size
        margin = 18
        top_bar_h = 64
        bottom_panel_h = 232
        arena_top = margin + top_bar_h + 12
        arena_bottom = height - bottom_panel_h - margin - 12
        arena_h = max(200, arena_bottom - arena_top)

        column_w = min(410, int((width - margin * 2) * 0.34))
        left_x = margin
        right_x = width - margin - column_w

        self.card_rects.clear()
        self._layout_column(self._party_combatants(), left_x, arena_top + 28, column_w, arena_h - 28)
        self._layout_column(self._enemy_combatants(), right_x, arena_top + 28, column_w, arena_h - 28)

        # Action panel button rects
        bottom_y = height - bottom_panel_h - margin
        action_panel_w = int((width - margin * 3) * 0.44)
        self.action_button_rects.clear()

        if self.is_player_turn:
            actions = self.active_combatant.action_ids
            btn_x = margin + 14
            btn_w = action_panel_w - 28
            list_top = bottom_y + 48
            available_h = bottom_panel_h - 62
            gap = 8
            count = max(1, len(actions))
            btn_h = min(54, max(36, (available_h - gap * (count - 1)) // count))
            for idx, action_id in enumerate(actions):
                y = list_top + idx * (btn_h + gap)
                self.action_button_rects[action_id] = pygame.Rect(btn_x, y, btn_w, btn_h)

        # Combat log panel rect (wider & taller for readability)
        log_x = margin * 2 + action_panel_w
        log_w = width - log_x - margin
        self.log_panel_rect = pygame.Rect(log_x, bottom_y, log_w, bottom_panel_h)

        # Outcome banner button rects
        banner_w = 540 if self.on_return_to_tavern is not None else 460
        banner_h = 186
        banner_rect = pygame.Rect(
            (width - banner_w) // 2,
            arena_top + (arena_h - banner_h) // 2,
            banner_w,
            banner_h,
        )
        if self.on_return_to_tavern is not None and not self.allow_restart:
            self.return_tavern_button_rect = pygame.Rect(
                banner_rect.centerx - 135, banner_rect.bottom - 58, 270, 42
            )
            self.restart_button_rect = pygame.Rect(0, 0, 0, 0)
        elif self.on_return_to_tavern is not None:
            btn_w = 236
            gap = 16
            left_btn_x = banner_rect.centerx - btn_w - gap // 2
            right_btn_x = banner_rect.centerx + gap // 2
            btn_y = banner_rect.bottom - 58
            self.return_tavern_button_rect = pygame.Rect(left_btn_x, btn_y, btn_w, 42)
            self.restart_button_rect = pygame.Rect(right_btn_x, btn_y, btn_w, 42)
        else:
            self.return_tavern_button_rect = pygame.Rect(0, 0, 0, 0)
            self.restart_button_rect = pygame.Rect(
                banner_rect.centerx - 135,
                banner_rect.bottom - 58,
                270,
                42,
            )

    def _layout_column(
        self,
        combatants: list[Combatant],
        x: int,
        top_y: int,
        width: int,
        available_h: int,
    ) -> None:
        if not combatants:
            return
        gap = 10
        count = len(combatants)
        card_h = min(84, max(58, (available_h - gap * (count - 1)) // count))
        for idx, combatant in enumerate(combatants):
            y = top_y + idx * (card_h + gap)
            self.card_rects[combatant.id] = pygame.Rect(x, y, width, card_h)

    def _draw_initiative_bar(self, surface: pygame.Surface) -> None:
        width, _ = self.screen_size
        bar_rect = pygame.Rect(18, 14, width - 36, 60)
        pygame.draw.rect(surface, _PANEL_BG, bar_rect, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar_rect, width=1, border_radius=10)

        round_text = self._font_heading.render(f"Round {self.state.round_number}", True, _GOLD)
        surface.blit(round_text, (bar_rect.x + 14, bar_rect.y + 8))

        controls = "1-9: Action  |  Click/Enter: Target  |  Space/Continue: Advance Roll"
        if self.allow_restart:
            controls += "  |  R: New Fight  |  Esc: Quit"
        hint = self._font_small.render(
            controls,
            True,
            _TEXT_MUTED,
        )
        surface.blit(hint, (bar_rect.right - hint.get_width() - 14, bar_rect.y + 10))

        # Initiative chips
        chip_y = bar_rect.y + 32
        chip_x = bar_rect.x + 14
        active_id = self.active_combatant.id
        for cid in self.state.turn_order:
            combatant = self.state.combatants[cid]
            snap = self._display_snapshots.get(cid) if self._display_snapshots is not None else None
            disp_alive = snap.is_alive if snap is not None else combatant.is_alive
            is_active = cid == active_id and self.state.outcome is CombatOutcome.ONGOING
            text_color = _TEXT_PRIMARY if disp_alive else _TEXT_MUTED
            chip_label = self._font_small.render(combatant.name, True, text_color)
            chip_w = chip_label.get_width() + 24
            if chip_x + chip_w > bar_rect.right - 12:
                break

            chip_rect = pygame.Rect(chip_x, chip_y, chip_w, 22)
            bg_color = (62, 54, 34) if is_active else (40, 46, 62)
            if not disp_alive:
                bg_color = (29, 31, 39)
            border_color = _GOLD if is_active else _PANEL_BORDER

            pygame.draw.rect(surface, bg_color, chip_rect, border_radius=6)
            pygame.draw.rect(surface, border_color, chip_rect, width=2 if is_active else 1, border_radius=6)

            dot_color = _PARTY_ACCENT if combatant.team == "party" else _ENEMY_ACCENT
            if not disp_alive:
                dot_color = (90, 94, 106)
            pygame.draw.circle(surface, dot_color, (chip_rect.x + 9, chip_rect.centery), 4)
            surface.blit(chip_label, (chip_rect.x + 18, chip_rect.y + 3))
            chip_x += chip_w + 6

    def _draw_combatant_columns(self, surface: pygame.Surface) -> None:
        width, _ = self.screen_size
        margin = 18
        arena_top = 86
        column_w = min(410, int((width - margin * 2) * 0.34))

        party_hdr = self._font_heading.render("PARTY", True, _PARTY_ACCENT)
        surface.blit(party_hdr, (margin + 4, arena_top))

        enemy_hdr = self._font_heading.render("ENEMIES", True, _ENEMY_ACCENT)
        surface.blit(enemy_hdr, (width - margin - column_w + 4, arena_top))

        valid_target_ids = {c.id for c in self.get_current_valid_targets()}
        default_target = self.get_default_target()
        default_target_id = default_target.id if default_target is not None else None
        active_id = self.active_combatant.id

        showcase_entry = self.dice_showcase.entry
        showcase_actor_id = showcase_entry.actor_id if showcase_entry is not None else None
        showcase_target_id = showcase_entry.target_id if showcase_entry is not None else None

        for combatant in (*self._party_combatants(), *self._enemy_combatants()):
            rect = self.card_rects.get(combatant.id)
            if rect is None:
                continue
            self._draw_combatant_card(
                surface,
                combatant,
                rect,
                is_active=(combatant.id == active_id and self.state.outcome is CombatOutcome.ONGOING),
                is_valid_target=(combatant.id in valid_target_ids),
                is_default_target=(combatant.id == default_target_id),
                is_showcase_actor=(combatant.id == showcase_actor_id),
                is_showcase_target=(combatant.id == showcase_target_id),
            )

    def _draw_combatant_card(
        self,
        surface: pygame.Surface,
        combatant: Combatant,
        rect: pygame.Rect,
        *,
        is_active: bool,
        is_valid_target: bool,
        is_default_target: bool,
        is_showcase_actor: bool = False,
        is_showcase_target: bool = False,
    ) -> None:
        snap = (
            self._display_snapshots.get(combatant.id)
            if self._display_snapshots is not None
            else None
        )
        disp_hp = snap.hp if snap is not None else combatant.hp
        disp_max_hp = snap.max_hp if snap is not None else combatant.max_hp
        disp_alive = snap.is_alive if snap is not None else combatant.is_alive
        disp_temp_ac = snap.temp_ac_bonus if snap is not None else combatant.temp_ac_bonus
        disp_eff_ac = snap.effective_ac if snap is not None else combatant.effective_ac

        is_hovered = rect.collidepoint(self._hover_pos)
        bg = _CARD_BG if disp_alive else _CARD_DEFEATED_BG
        if is_valid_target and is_hovered:
            bg = (48, 60, 84)
        elif is_showcase_target:
            bg = (48, 44, 58)

        border_color = _PANEL_BORDER
        border_width = 1
        if is_active or is_showcase_actor:
            border_color = _GOLD
            border_width = 2
        if is_valid_target:
            border_color = _CYAN if is_hovered or is_default_target else (70, 134, 198)
            border_width = 3 if is_hovered else 2
        if is_showcase_target:
            border_color = _AMBER
            border_width = 3

        flash = self._flash_timers.get(combatant.id)
        if flash is not None:
            border_color = flash[1]
            border_width = 3

        pygame.draw.rect(surface, bg, rect, border_radius=10)
        pygame.draw.rect(surface, border_color, rect, width=border_width, border_radius=10)

        # Sprite from AssetProvider
        sprite_dim = max(44, min(64, rect.height - 16))
        sprite = self.assets.get_sprite(combatant.sprite_id, (sprite_dim, sprite_dim))
        sprite_x = rect.x + 10
        sprite_y = rect.centery - sprite_dim // 2
        surface.blit(sprite, (sprite_x, sprite_y))
        if not disp_alive:
            dim = pygame.Surface((sprite_dim, sprite_dim), pygame.SRCALPHA)
            dim.fill((12, 14, 20, 165))
            surface.blit(dim, (sprite_x, sprite_y))

        # Text & bars area
        info_x = sprite_x + sprite_dim + 12
        info_w = rect.right - info_x - 12

        name_color = _TEXT_PRIMARY if disp_alive else _TEXT_MUTED
        name_surf = self._font_heading.render(combatant.name, True, name_color)
        surface.blit(name_surf, (info_x, rect.y + 8))

        # AC badge (top-right)
        ac_label_text = (
            f"AC {disp_eff_ac} (+{disp_temp_ac})"
            if disp_temp_ac > 0
            else f"AC {disp_eff_ac}"
        )
        ac_bg = (52, 68, 92) if disp_temp_ac > 0 else (46, 52, 68)
        ac_fg = _CYAN if disp_temp_ac > 0 else _TEXT_PRIMARY
        ac_surf = self._font_small.render(ac_label_text, True, ac_fg)
        ac_rect = pygame.Rect(
            rect.right - ac_surf.get_width() - 20,
            rect.y + 8,
            ac_surf.get_width() + 12,
            22,
        )
        pygame.draw.rect(surface, ac_bg, ac_rect, border_radius=6)
        surface.blit(ac_surf, (ac_rect.x + 6, ac_rect.y + 4))

        # Status tags row
        tag_x = info_x
        tag_y = rect.y + 32
        if not disp_alive:
            self._draw_badge(surface, "DEFEATED", (92, 34, 38), _RED, tag_x, tag_y)
        elif self._impact_resolved and combatant.id == self.state.surrendered_enemy_id:
            self._draw_badge(surface, "SURRENDERED", (86, 70, 26), _GOLD, tag_x, tag_y)
        else:
            if is_showcase_actor:
                tag_x = self._draw_badge(surface, "ACTING", (86, 70, 26), _GOLD, tag_x, tag_y) + 6
            elif is_active:
                tag_x = self._draw_badge(surface, "ACTIVE", (86, 70, 26), _GOLD, tag_x, tag_y) + 6
            if disp_temp_ac > 0:
                tag_x = self._draw_badge(surface, "DEFENDING", (42, 74, 96), _CYAN, tag_x, tag_y) + 6
            if is_valid_target:
                label = "TARGET [Enter]" if is_default_target else "CLICK TARGET"
                self._draw_badge(surface, label, (34, 62, 86), _CYAN, tag_x, tag_y)

        # HP bar
        hp_bar_y = rect.bottom - 22
        hp_bar_rect = pygame.Rect(info_x, hp_bar_y, info_w, 14)
        pygame.draw.rect(surface, (22, 25, 34), hp_bar_rect, border_radius=5)

        ratio = disp_hp / disp_max_hp if disp_max_hp > 0 else 0.0
        fill_w = int(hp_bar_rect.width * max(0.0, min(1.0, ratio)))
        if fill_w > 0:
            hp_color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
            pygame.draw.rect(
                surface,
                hp_color,
                pygame.Rect(hp_bar_rect.x, hp_bar_rect.y, fill_w, hp_bar_rect.height),
                border_radius=5,
            )
        pygame.draw.rect(surface, _PANEL_BORDER, hp_bar_rect, width=1, border_radius=5)

        hp_text = self._font_small.render(f"HP {disp_hp}/{disp_max_hp}", True, _TEXT_PRIMARY)
        surface.blit(
            hp_text,
            (hp_bar_rect.centerx - hp_text.get_width() // 2, hp_bar_rect.y - 1),
        )

    def _draw_badge(
        self,
        surface: pygame.Surface,
        text: str,
        bg: Color,
        fg: Color,
        x: int,
        y: int,
    ) -> int:
        surf = self._font_small.render(text, True, fg)
        rect = pygame.Rect(x, y, surf.get_width() + 10, 18)
        pygame.draw.rect(surface, bg, rect, border_radius=4)
        surface.blit(surf, (rect.x + 5, rect.y + 2))
        return rect.right

    def _draw_center_area(self, surface: pygame.Surface) -> None:
        width, height = self.screen_size
        margin = 18
        bottom_panel_h = 232
        arena_top = 86
        arena_bottom = height - bottom_panel_h - margin - 12
        arena_h = max(200, arena_bottom - arena_top)
        cx = width // 2
        cy = arena_top + arena_h // 2

        if self.dice_showcase.is_active:
            column_w = min(410, int((width - margin * 2) * 0.34))
            avail_w = max(260, width - (margin + column_w) * 2 - 20)
            panel_w = min(380, avail_w)
            panel_h = min(344, arena_h - 8)
            panel_rect = pygame.Rect(cx - panel_w // 2, cy - panel_h // 2, panel_w, panel_h)
            self.dice_showcase.render(surface, panel_rect, hover_pos=self._hover_pos)
            return

        if self.state.outcome is not CombatOutcome.ONGOING:
            return

        actor = self.active_combatant
        if self.is_player_turn:
            title = f"{actor.name}'s Turn"
            action = self.get_selected_action()
            subtitle = (
                f"Selected: {action.name}"
                if action is not None
                else "Choose an action below"
            )
            prompt = "Click a highlighted card or press Enter"
            accent = _GOLD
        else:
            title = f"{actor.name}'s Turn"
            subtitle = "Enemy preparing action..."
            prompt = "Stand by for dice roll"
            accent = _ENEMY_ACCENT

        panel = pygame.Rect(cx - 150, cy - 60, 300, 120)
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=12)
        pygame.draw.rect(surface, accent, panel, width=2, border_radius=12)

        t_surf = self._font_heading.render(title, True, accent)
        s_surf = self._font_body.render(subtitle, True, _TEXT_PRIMARY)
        p_surf = self._font_small.render(prompt, True, _TEXT_MUTED)

        surface.blit(t_surf, (panel.centerx - t_surf.get_width() // 2, panel.y + 18))
        surface.blit(s_surf, (panel.centerx - s_surf.get_width() // 2, panel.y + 52))
        surface.blit(p_surf, (panel.centerx - p_surf.get_width() // 2, panel.y + 84))

    def _draw_action_panel(self, surface: pygame.Surface) -> None:
        width, height = self.screen_size
        margin = 18
        panel_h = 232
        panel_y = height - panel_h - margin
        panel_w = int((width - margin * 3) * 0.44)
        panel_rect = pygame.Rect(margin, panel_y, panel_w, panel_h)

        pygame.draw.rect(surface, _PANEL_BG, panel_rect, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel_rect, width=1, border_radius=10)

        if self.dice_showcase.is_active:
            hdr_text = "Resolving Dice Roll..."
            hdr_color = _GOLD
        elif self.state.outcome is not CombatOutcome.ONGOING:
            hdr_text = "Actions — Encounter Ended"
            hdr_color = _TEXT_MUTED
        elif self.is_player_turn:
            hdr_text = f"Actions — {self.active_combatant.name}"
            hdr_color = _GOLD
        else:
            hdr_text = f"Enemy Turn — {self.active_combatant.name}"
            hdr_color = _ENEMY_ACCENT

        hdr = self._font_heading.render(hdr_text, True, hdr_color)
        surface.blit(hdr, (panel_rect.x + 14, panel_rect.y + 12))

        if self.dice_showcase.is_active:
            prompt = (
                "Rolling dice... Click or press Space to reveal."
                if self.dice_showcase.is_rolling_phase
                else "Review the roll above, then click Continue or press Space."
            )
            msg_surf = self._font_body.render(prompt, True, _TEXT_MUTED)
            surface.blit(msg_surf, (panel_rect.x + 16, panel_rect.y + 66))
            return

        if not self.is_player_turn:
            over = self.state.outcome is not CombatOutcome.ONGOING
            if not over:
                msg = "Waiting for enemy action..."
            elif self.allow_restart:
                msg = "Press R or click New Random Fight to start another battle."
            else:
                msg = f"Click {self.return_button_label} to leave the battle."
            msg_surf = self._font_body.render(msg, True, _TEXT_MUTED)
            surface.blit(msg_surf, (panel_rect.x + 16, panel_rect.y + 66))
            return

        for idx, action_id in enumerate(self.active_combatant.action_ids, start=1):
            rect = self.action_button_rects.get(action_id)
            if rect is None:
                continue
            action = self.data.actions[action_id]
            is_selected = action_id == self.selected_action_id
            is_hovered = rect.collidepoint(self._hover_pos)

            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if is_hovered else _BUTTON_BG)
            border = _GOLD if is_selected else (_CYAN if is_hovered else _PANEL_BORDER)
            pygame.draw.rect(surface, bg, rect, border_radius=8)
            pygame.draw.rect(surface, border, rect, width=2 if is_selected else 1, border_radius=8)

            summary = self._format_action_summary(action)
            title = self._font_body.render(f"[{idx}] {action.name}", True, _TEXT_PRIMARY)
            meta = self._font_small.render(summary, True, _GOLD if is_selected else _CYAN)

            surface.blit(title, (rect.x + 12, rect.y + 7))
            surface.blit(meta, (rect.right - meta.get_width() - 12, rect.y + 9))

            if action.description and rect.height >= 44:
                desc = self._truncate_text(action.description, self._font_small, rect.width - 24)
                desc_surf = self._font_small.render(desc, True, _TEXT_MUTED)
                surface.blit(desc_surf, (rect.x + 12, rect.y + 28))

    def _draw_combat_log(self, surface: pygame.Surface) -> None:
        panel_rect = self.log_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel_rect, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel_rect, width=1, border_radius=10)

        hdr = self._font_heading.render("Dice & Combat Log", True, _TEXT_PRIMARY)
        surface.blit(hdr, (panel_rect.x + 14, panel_rect.y + 12))

        # Word-wrap recent log events (holding newest events until die settles).
        visible_log = (
            self.state.log[: self._visible_log_limit]
            if self._visible_log_limit is not None
            else self.state.log
        )
        max_text_w = panel_rect.width - 28
        wrapped_lines: list[tuple[str, Color]] = []
        for event in visible_log[-40:]:
            color = self._event_color(event)
            prefix = f"[R{event.round_number}] "
            for line in self._wrap_text(prefix + event.message, self._font_log, max_text_w):
                wrapped_lines.append((line, color))

        line_h = 25
        max_visible = max(1, (panel_rect.height - 52) // line_h)
        max_offset = max(0, len(wrapped_lines) - max_visible)
        self.log_scroll_offset = max(0, min(self.log_scroll_offset, max_offset))

        if self.log_scroll_offset > 0:
            scroll_hint = self._font_small.render(
                f"Scrolled +{self.log_scroll_offset} (Wheel to scroll)",
                True,
                _GOLD,
            )
        else:
            scroll_hint = self._font_small.render("Mouse wheel to scroll", True, _TEXT_MUTED)
        surface.blit(
            scroll_hint,
            (panel_rect.right - scroll_hint.get_width() - 14, panel_rect.y + 15),
        )

        end_idx = len(wrapped_lines) - self.log_scroll_offset
        start_idx = max(0, end_idx - max_visible)
        visible = wrapped_lines[start_idx:end_idx]

        y = panel_rect.y + 44
        for text, color in visible:
            line_surf = self._font_log.render(text, True, color)
            surface.blit(line_surf, (panel_rect.x + 14, y))
            y += line_h

    def _draw_outcome_banner(self, surface: pygame.Surface) -> None:
        width, height = self.screen_size
        arena_top = 86
        arena_h = max(200, (height - 232 - 18 - 12) - arena_top)
        banner_w = 540 if self.on_return_to_tavern is not None else 460
        banner_h = 186
        banner_rect = pygame.Rect(
            (width - banner_w) // 2,
            arena_top + (arena_h - banner_h) // 2,
            banner_w,
            banner_h,
        )

        dim = pygame.Surface((banner_w + 16, banner_h + 16), pygame.SRCALPHA)
        dim.fill((8, 10, 16, 170))
        surface.blit(dim, (banner_rect.x - 8, banner_rect.y - 8))

        is_victory = self.state.outcome is CombatOutcome.VICTORY
        accent = _GOLD if is_victory else _RED
        title_text = "VICTORY!" if is_victory else "DEFEAT"
        if is_victory and self.state.surrendered_enemy_id is not None:
            subtitle_text = "An enemy surrendered! Continue to question them."
        elif is_victory:
            subtitle_text = "All enemies have been vanquished."
        else:
            subtitle_text = "Your party has fallen in battle."

        pygame.draw.rect(surface, (28, 33, 46), banner_rect, border_radius=14)
        pygame.draw.rect(surface, accent, banner_rect, width=3, border_radius=14)

        title = self._font_banner.render(title_text, True, accent)
        subtitle = self._font_body.render(subtitle_text, True, _TEXT_PRIMARY)
        surface.blit(title, (banner_rect.centerx - title.get_width() // 2, banner_rect.y + 22))
        surface.blit(subtitle, (banner_rect.centerx - subtitle.get_width() // 2, banner_rect.y + 78))

        if self.on_return_to_tavern is not None:
            tavern_rect = self.return_tavern_button_rect
            tavern_hover = tavern_rect.collidepoint(self._hover_pos)
            tavern_bg = (58, 134, 84) if tavern_hover else (44, 106, 68)
            pygame.draw.rect(surface, tavern_bg, tavern_rect, border_radius=8)
            pygame.draw.rect(surface, _GOLD, tavern_rect, width=2, border_radius=8)
            tavern_label = self._font_heading.render(self.return_button_label, True, _TEXT_PRIMARY)
            surface.blit(
                tavern_label,
                (
                    tavern_rect.centerx - tavern_label.get_width() // 2,
                    tavern_rect.centery - tavern_label.get_height() // 2,
                ),
            )

        if not self.allow_restart:
            return

        btn_rect = self.restart_button_rect
        hovered = btn_rect.collidepoint(self._hover_pos)
        btn_bg = (74, 98, 146) if hovered else (54, 72, 110)
        pygame.draw.rect(surface, btn_bg, btn_rect, border_radius=8)
        pygame.draw.rect(surface, accent, btn_rect, width=2, border_radius=8)

        btn_label = self._font_heading.render("New Random Fight  [R]", True, _TEXT_PRIMARY)
        surface.blit(
            btn_label,
            (
                btn_rect.centerx - btn_label.get_width() // 2,
                btn_rect.centery - btn_label.get_height() // 2,
            ),
        )

    def _format_action_summary(self, action: Action) -> str:
        if action.action_type is ActionType.ATTACK:
            tag = "AUTO-HIT" if action.auto_hit else (action.ability.value if action.ability else "ATK")
            return f"{tag} | {action.damage_dice}"
        if action.action_type is ActionType.HEAL:
            target = "SELF" if action.target_side is TargetSide.SELF else "ALLY"
            return f"HEAL {target} | {action.heal_dice}"
        return f"DEFEND | +{action.ac_bonus} AC"

    def _event_color(self, event: CombatEvent) -> Color:
        if event.event_type == "attack_crit":
            return _GOLD
        if event.event_type == "attack_hit":
            return (242, 176, 152)
        if event.event_type == "attack_miss":
            return _TEXT_MUTED
        if event.event_type == "heal":
            return _GREEN
        if event.event_type == "defend":
            return _CYAN
        if event.event_type == "defeated":
            return _RED
        if event.event_type == "enemy_surrender":
            return _GOLD
        if event.event_type == "combat_end":
            return _GOLD if self.state.outcome is CombatOutcome.VICTORY else _RED
        return (176, 186, 212)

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
