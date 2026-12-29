"""BG3-inspired center dice roll showcase and floating consequence popups."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from fenrigaard.core.dice import RollMode, RollResult
from fenrigaard.core.models import CombatEvent
from fenrigaard.core.rules import CheckResult

Color = tuple[int, int, int]

_PANEL_BG: Color = (28, 33, 46)
_PANEL_BORDER: Color = (72, 84, 112)
_TEXT_PRIMARY: Color = (242, 246, 252)
_TEXT_MUTED: Color = (164, 176, 198)
_GOLD: Color = (242, 194, 78)
_CYAN: Color = (92, 186, 255)
_GREEN: Color = (74, 206, 112)
_RED: Color = (232, 88, 88)
_VIOLET: Color = (176, 132, 255)
_BTN_BG: Color = (52, 68, 102)
_BTN_HOVER: Color = (70, 92, 136)

_ROLL_PHASE_DURATION = 0.85
_IMPACT_DELAY = 0.22


@dataclass
class FloatingPopup:
    """Rising, fading consequence badge drawn over a combatant card."""

    text: str
    color: Color
    x: float
    y: float
    elapsed: float = 0.0
    duration: float = 2.0
    rise_px: float = 44.0

    @property
    def is_expired(self) -> bool:
        """Return True once the popup lifetime has elapsed."""
        return self.elapsed >= self.duration

    def update(self, dt: float) -> None:
        """Advance popup lifetime by clamped `dt`."""
        self.elapsed += max(0.0, dt)

    def render(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        """Render the floating text with a dark pill backdrop and smooth fade."""
        if self.is_expired:
            return
        progress = min(1.0, self.elapsed / self.duration)
        offset_y = -self.rise_px * (1.0 - (1.0 - progress) ** 2)
        alpha = 255 if progress < 0.7 else int(255 * max(0.0, (1.0 - progress) / 0.3))

        label = font.render(self.text, True, self.color)
        pad_x, pad_y = 10, 4
        pill_w = label.get_width() + pad_x * 2
        pill_h = label.get_height() + pad_y * 2

        pill = pygame.Surface((pill_w, pill_h), pygame.SRCALPHA)
        pygame.draw.rect(
            pill,
            (16, 19, 28, int(alpha * 0.9)),
            pygame.Rect(0, 0, pill_w, pill_h),
            border_radius=8,
        )
        pygame.draw.rect(
            pill,
            (*self.color, alpha),
            pygame.Rect(0, 0, pill_w, pill_h),
            width=2,
            border_radius=8,
        )
        label.set_alpha(alpha)
        pill.blit(label, (pad_x, pad_y))

        draw_x = int(self.x - pill_w / 2)
        draw_y = int(self.y + offset_y - pill_h / 2)
        surface.blit(pill, (draw_x, draw_y))


@dataclass(frozen=True)
class ShowcaseEntry:
    """Snapshot of a single combat action's rolls and outcome for display."""

    actor_id: str | None
    target_id: str | None
    actor_name: str
    target_name: str
    action_name: str
    event_type: str
    target_ac: int | None
    attack_roll: RollResult | None
    damage_roll: RollResult | None
    heal_roll: RollResult | None
    amount: int
    target_defeated: bool
    target_surrendered: bool = False
    check_result: CheckResult | None = None
    roll_mode: RollMode = RollMode.NORMAL
    outcome_title: str = ""
    outcome_detail: str = ""


class DiceShowcase:
    """Center-screen animated polyhedral dice roll and explicit-Continue result display."""

    def __init__(
        self,
        roll_duration: float = _ROLL_PHASE_DURATION,
        impact_delay: float = _IMPACT_DELAY,
        require_continue: bool = True,
    ) -> None:
        self.roll_duration = max(0.05, roll_duration)
        self.impact_delay = max(0.0, impact_delay)
        self.require_continue = require_continue
        self.entry: ShowcaseEntry | None = None
        self.elapsed: float = 0.0
        self.continue_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 26)
        self._font_sub = pygame.font.Font(None, 22)
        self._font_die = pygame.font.Font(None, 56)
        self._font_verdict = pygame.font.Font(None, 34)
        self._font_math = pygame.font.Font(None, 24)
        self._font_button = pygame.font.Font(None, 25)
        self._font_hint = pygame.font.Font(None, 19)

    @property
    def is_active(self) -> bool:
        """Return True while an action showcase is still open."""
        return self.entry is not None

    @property
    def is_rolling_phase(self) -> bool:
        """Return True while the die is still tumbling."""
        return self.entry is not None and self.elapsed < self.roll_duration

    @property
    def impact_time(self) -> float:
        """Return timestamp when card/log consequences should resolve after die settles."""
        return self.roll_duration + self.impact_delay

    @property
    def is_impact_ready(self) -> bool:
        """Return True once the post-settle impact delay has elapsed."""
        return self.entry is not None and self.elapsed >= self.impact_time

    @property
    def is_waiting_continue(self) -> bool:
        """Return True when the roll has settled and awaits player confirmation."""
        return self.entry is not None and self.elapsed >= self.roll_duration

    def start(
        self,
        events: list[CombatEvent],
        *,
        actor_name: str,
        target_name: str,
        action_name: str,
        target_ac: int | None,
    ) -> None:
        """Populate and start the showcase from `perform_action` events."""
        primary: CombatEvent | None = None
        target_defeated = False
        target_surrendered = False
        for ev in events:
            if ev.event_type in ("attack_hit", "attack_crit", "attack_miss", "heal", "defend"):
                primary = ev
            elif ev.event_type == "defeated":
                target_defeated = True
            elif ev.event_type == "enemy_surrender":
                target_surrendered = True

        if primary is None:
            self.clear()
            return

        self.entry = ShowcaseEntry(
            actor_id=primary.actor_id,
            target_id=primary.target_id,
            actor_name=actor_name,
            target_name=target_name,
            action_name=action_name,
            event_type=primary.event_type,
            target_ac=target_ac,
            attack_roll=primary.attack_roll,
            damage_roll=primary.damage_roll,
            heal_roll=primary.heal_roll,
            amount=primary.amount,
            target_defeated=target_defeated,
            target_surrendered=target_surrendered,
        )
        self.elapsed = 0.0

    def start_skill_check(
        self,
        check_result: CheckResult,
        *,
        actor_name: str,
        choice_label: str,
        mode: RollMode = RollMode.NORMAL,
        outcome_title: str = "",
        outcome_detail: str = "",
    ) -> None:
        """Populate and start the BG3-style d20 showcase for a narrative skill check."""
        self.entry = ShowcaseEntry(
            actor_id=None,
            target_id=None,
            actor_name=actor_name,
            target_name=choice_label,
            action_name=f"{check_result.ability.value} Check (DC {check_result.dc})",
            event_type="skill_check",
            target_ac=None,
            attack_roll=check_result.roll_result,
            damage_roll=None,
            heal_roll=None,
            amount=check_result.total,
            target_defeated=False,
            target_surrendered=False,
            check_result=check_result,
            roll_mode=mode,
            outcome_title=outcome_title,
            outcome_detail=outcome_detail,
        )
        self.elapsed = 0.0

    def advance(self) -> bool:
        """Advance one step: rolling/pre-impact -> resolved result, or result -> dismissed.

        Returns True if the showcase was dismissed, False if still open.
        """
        if self.entry is None:
            return True
        if self.elapsed < self.impact_time:
            self.elapsed = self.impact_time
            return False
        self.clear()
        return True

    def skip(self) -> None:
        """Immediately dismiss the active showcase."""
        self.clear()

    def clear(self) -> None:
        """Reset showcase to idle."""
        self.entry = None
        self.elapsed = 0.0
        self.continue_button_rect = pygame.Rect(0, 0, 0, 0)

    def update(self, dt: float) -> None:
        """Advance rolling + impact timers and hold indefinitely in result phase."""
        if self.entry is None:
            return
        self.elapsed += max(0.0, dt)
        if self.require_continue:
            if self.elapsed > self.impact_time:
                self.elapsed = self.impact_time
        elif self.elapsed >= self.impact_time + 1.25:
            self.clear()

    def render(
        self,
        surface: pygame.Surface,
        panel_rect: pygame.Rect,
        hover_pos: tuple[int, int] = (-1, -1),
    ) -> None:
        """Render the BG3-style dice roll panel centered in `panel_rect`."""
        entry = self.entry
        if entry is None:
            return

        accent = self._accent_color(entry)
        border = accent if not self.is_rolling_phase else _GOLD

        pygame.draw.rect(surface, _PANEL_BG, panel_rect, border_radius=14)
        pygame.draw.rect(surface, border, panel_rect, width=2, border_radius=14)

        # Header: Actor -> Action -> Target
        header_text = f"{entry.actor_name}: {entry.action_name}"
        header_surf = self._font_title.render(
            self._truncate(header_text, self._font_title, panel_rect.width - 24),
            True,
            _TEXT_PRIMARY,
        )
        surface.blit(
            header_surf,
            (panel_rect.centerx - header_surf.get_width() // 2, panel_rect.y + 12),
        )

        if entry.event_type == "skill_check":
            target_line = entry.target_name
            if entry.roll_mode is RollMode.ADVANTAGE:
                target_line = f"[ADVANTAGE]  {target_line}"
            elif entry.roll_mode is RollMode.DISADVANTAGE:
                target_line = f"[DISADVANTAGE]  {target_line}"
            sub_color = _GREEN if entry.roll_mode is RollMode.ADVANTAGE else _TEXT_MUTED
        else:
            target_line = (
                f"Target: {entry.target_name}"
                if entry.target_name != entry.actor_name
                else "Target: Self"
            )
            if entry.target_ac is not None and entry.event_type in (
                "attack_hit",
                "attack_crit",
                "attack_miss",
            ):
                target_line += f"  (AC {entry.target_ac})"
            sub_color = _TEXT_MUTED
        sub_surf = self._font_sub.render(
            self._truncate(target_line, self._font_sub, panel_rect.width - 24),
            True,
            sub_color,
        )
        surface.blit(
            sub_surf,
            (panel_rect.centerx - sub_surf.get_width() // 2, panel_rect.y + 36),
        )

        # Center stylized polyhedral die
        die_center = (panel_rect.centerx, panel_rect.y + 118)
        self._draw_die(surface, die_center, entry, accent)

        if self.is_rolling_phase:
            self.continue_button_rect = pygame.Rect(0, 0, 0, 0)
            rolling_label = self._rolling_caption(entry)
            roll_surf = self._font_verdict.render(rolling_label, True, _GOLD)
            surface.blit(
                roll_surf,
                (panel_rect.centerx - roll_surf.get_width() // 2, panel_rect.y + 206),
            )
            hint = self._font_hint.render("Click or Space to reveal result", True, _TEXT_MUTED)
            surface.blit(
                hint,
                (panel_rect.centerx - hint.get_width() // 2, panel_rect.bottom - 24),
            )
        else:
            self._draw_result_details(surface, panel_rect, entry, accent, hover_pos)

    def _draw_die(
        self,
        surface: pygame.Surface,
        center: tuple[int, int],
        entry: ShowcaseEntry,
        accent: Color,
    ) -> None:
        cx, cy = center
        is_rolling = self.is_rolling_phase
        radius = 50

        if is_rolling:
            # Ease-out spin so the die visibly decelerates before settling
            t = min(1.0, self.elapsed / self.roll_duration)
            eased = 1.0 - (1.0 - t) ** 2
            angle = eased * math.tau * 1.4
            die_sides = self._die_sides(entry)
            display_val = str((int(eased * 16) % die_sides) + 1)
            fill_color = (44, 52, 76)
            edge_color = _GOLD
            num_color = _TEXT_PRIMARY
        else:
            angle = 0.0
            display_val = self._final_die_face(entry)
            edge_color = accent
            if entry.attack_roll and entry.attack_roll.is_critical_hit:
                fill_color = (96, 74, 24)
                num_color = _GOLD
            elif entry.attack_roll and entry.attack_roll.is_critical_miss:
                fill_color = (94, 28, 32)
                num_color = _RED
            else:
                fill_color = (38, 46, 66)
                num_color = _TEXT_PRIMARY

        if not is_rolling and (
            (entry.attack_roll and (entry.attack_roll.is_critical_hit or entry.attack_roll.is_critical_miss))
            or entry.event_type == "heal"
        ):
            pygame.draw.circle(surface, edge_color, (cx, cy), radius + 6, width=2)

        if entry.event_type == "defend":
            shield_pts = [
                (cx, cy - radius),
                (cx + int(radius * 0.85), cy - int(radius * 0.55)),
                (cx + int(radius * 0.72), cy + int(radius * 0.35)),
                (cx, cy + radius),
                (cx - int(radius * 0.72), cy + int(radius * 0.35)),
                (cx - int(radius * 0.85), cy - int(radius * 0.55)),
            ]
            pygame.draw.polygon(surface, fill_color, shield_pts)
            pygame.draw.polygon(surface, edge_color, shield_pts, width=3)
        elif entry.attack_roll is not None:
            outer = self._regular_polygon(cx, cy, radius, 6, angle - math.pi / 2)
            inner = self._regular_polygon(cx, cy, int(radius * 0.58), 3, angle + math.pi / 2)
            pygame.draw.polygon(surface, fill_color, outer)
            pygame.draw.polygon(surface, edge_color, outer, width=3)
            pygame.draw.polygon(surface, edge_color, inner, width=2)
            for idx in range(3):
                pygame.draw.line(surface, _PANEL_BORDER, inner[idx], outer[idx * 2], width=1)
                pygame.draw.line(surface, _PANEL_BORDER, inner[idx], outer[(idx * 2 + 1) % 6], width=1)
        else:
            outer = self._regular_polygon(cx, cy, radius, 8, angle + math.pi / 8)
            inner = self._regular_polygon(cx, cy, int(radius * 0.62), 4, angle)
            pygame.draw.polygon(surface, fill_color, outer)
            pygame.draw.polygon(surface, edge_color, outer, width=3)
            pygame.draw.polygon(surface, edge_color, inner, width=1)

        val_surf = self._font_die.render(display_val, True, num_color)
        surface.blit(
            val_surf,
            (cx - val_surf.get_width() // 2, cy - val_surf.get_height() // 2),
        )

    def _draw_result_details(
        self,
        surface: pygame.Surface,
        panel_rect: pygame.Rect,
        entry: ShowcaseEntry,
        accent: Color,
        hover_pos: tuple[int, int],
    ) -> None:
        # 1. Verdict pill
        verdict = self._verdict_text(entry)
        verdict_surf = self._font_verdict.render(verdict, True, accent)
        pill_w = verdict_surf.get_width() + 26
        pill_h = verdict_surf.get_height() + 6
        pill_rect = pygame.Rect(
            panel_rect.centerx - pill_w // 2,
            panel_rect.y + 180,
            pill_w,
            pill_h,
        )
        pygame.draw.rect(surface, (20, 24, 34), pill_rect, border_radius=8)
        pygame.draw.rect(surface, accent, pill_rect, width=2, border_radius=8)
        surface.blit(
            verdict_surf,
            (pill_rect.centerx - verdict_surf.get_width() // 2, pill_rect.y + 3),
        )

        # 2. Formula line
        formula = self._formula_text(entry)
        if formula:
            f_surf = self._font_math.render(
                self._truncate(formula, self._font_math, panel_rect.width - 24),
                True,
                _TEXT_PRIMARY,
            )
            surface.blit(
                f_surf,
                (panel_rect.centerx - f_surf.get_width() // 2, pill_rect.bottom + 8),
            )

        # 3. Consequence line (combined with DEFEATED / SURRENDERED tag if applicable)
        consequence, cons_color = self._consequence_text(entry)
        if entry.target_surrendered:
            consequence = f"{consequence}  |  SURRENDERED!" if consequence else f"{entry.target_name} SURRENDERED!"
            cons_color = _GOLD
        elif entry.target_defeated and consequence:
            consequence = f"{consequence}  |  DEFEATED!"
        elif entry.target_defeated:
            consequence = f"{entry.target_name} DEFEATED!"
            cons_color = _RED

        if consequence:
            c_surf = self._font_title.render(
                self._truncate(consequence, self._font_title, panel_rect.width - 24),
                True,
                cons_color,
            )
            surface.blit(
                c_surf,
                (panel_rect.centerx - c_surf.get_width() // 2, pill_rect.bottom + 34),
            )

        # 4. Prominent Continue button
        btn_w = min(240, panel_rect.width - 40)
        btn_h = 38
        btn_rect = pygame.Rect(
            panel_rect.centerx - btn_w // 2,
            panel_rect.bottom - btn_h - 14,
            btn_w,
            btn_h,
        )
        self.continue_button_rect = btn_rect
        hovered = btn_rect.collidepoint(hover_pos)
        pygame.draw.rect(surface, _BTN_HOVER if hovered else _BTN_BG, btn_rect, border_radius=8)
        pygame.draw.rect(surface, _GOLD if hovered else accent, btn_rect, width=2, border_radius=8)

        btn_label = self._font_button.render("Continue  [Space]", True, _TEXT_PRIMARY)
        surface.blit(
            btn_label,
            (
                btn_rect.centerx - btn_label.get_width() // 2,
                btn_rect.centery - btn_label.get_height() // 2,
            ),
        )

    def _accent_color(self, entry: ShowcaseEntry) -> Color:
        if entry.event_type == "skill_check" and entry.check_result is not None:
            cr = entry.check_result
            if cr.is_critical_success:
                return _GOLD
            if cr.is_critical_failure:
                return _RED
            return _GREEN if cr.success else _RED
        if entry.event_type == "attack_crit":
            return _GOLD
        if entry.event_type == "attack_hit":
            return _VIOLET if entry.attack_roll is None else _RED
        if entry.event_type == "attack_miss":
            return _RED if (entry.attack_roll and entry.attack_roll.is_critical_miss) else _TEXT_MUTED
        if entry.event_type == "heal":
            return _GREEN
        return _CYAN

    def _die_sides(self, entry: ShowcaseEntry) -> int:
        if entry.attack_roll is not None:
            return 20
        roll_obj = entry.damage_roll or entry.heal_roll
        if roll_obj is not None and "d" in roll_obj.expression.lower():
            tail = roll_obj.expression.lower().split("d", 1)[1]
            digits = ""
            for ch in tail:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                return max(4, int(digits))
        return 20

    def _final_die_face(self, entry: ShowcaseEntry) -> str:
        if entry.attack_roll is not None:
            die_val = entry.attack_roll.kept_rolls[0] if entry.attack_roll.kept_rolls else entry.attack_roll.total
            return str(die_val)
        if entry.damage_roll is not None:
            return str(entry.damage_roll.total)
        if entry.heal_roll is not None:
            return str(entry.heal_roll.total)
        if entry.event_type == "defend":
            return f"+{entry.amount}"
        return "-"

    def _rolling_caption(self, entry: ShowcaseEntry) -> str:
        if entry.attack_roll is not None:
            return "Rolling d20..."
        if entry.damage_roll is not None:
            return f"Rolling {entry.damage_roll.expression}..."
        if entry.heal_roll is not None:
            return f"Rolling {entry.heal_roll.expression}..."
        return "Raising Guard..."

    def _verdict_text(self, entry: ShowcaseEntry) -> str:
        if entry.event_type == "skill_check" and entry.check_result is not None:
            cr = entry.check_result
            if cr.is_critical_success:
                return "CRITICAL SUCCESS!"
            if cr.is_critical_failure:
                return "CRITICAL FAILURE!"
            return "SUCCESS!" if cr.success else "FAILURE!"
        if entry.event_type == "attack_crit":
            return "CRITICAL HIT!"
        if entry.event_type == "attack_hit":
            return "AUTO-HIT!" if entry.attack_roll is None else "HIT!"
        if entry.event_type == "attack_miss":
            if entry.attack_roll and entry.attack_roll.is_critical_miss:
                return "CRITICAL MISS!"
            return "MISS"
        if entry.event_type == "heal":
            return "HEALED!"
        return "DEFENDING!"

    def _formula_text(self, entry: ShowcaseEntry) -> str:
        if entry.event_type == "skill_check" and entry.check_result is not None:
            cr = entry.check_result
            die = (
                cr.roll_result.kept_rolls[0]
                if cr.roll_result.kept_rolls
                else cr.roll_result.total
            )
            mod_total = cr.modifier + cr.proficiency
            mod_part = f" + {mod_total}" if mod_total >= 0 else f" - {abs(mod_total)}"
            return f"d20 [{die}]{mod_part} = {cr.total}  vs  DC {cr.dc}"
        if entry.attack_roll is not None:
            ar = entry.attack_roll
            die = ar.kept_rolls[0] if ar.kept_rolls else ar.total
            mod_part = f" + {ar.modifier}" if ar.modifier >= 0 else f" - {abs(ar.modifier)}"
            ac_part = f"  vs  AC {entry.target_ac}" if entry.target_ac is not None else ""
            return f"d20 [{die}]{mod_part} = {ar.total}{ac_part}"
        if entry.damage_roll is not None:
            dr = entry.damage_roll
            return f"{dr.expression}: {list(dr.kept_rolls)} {'+' if dr.modifier >= 0 else '-'} {abs(dr.modifier)}"
        if entry.heal_roll is not None:
            hr = entry.heal_roll
            return f"{hr.expression}: {list(hr.kept_rolls)} {'+' if hr.modifier >= 0 else '-'} {abs(hr.modifier)}"
        if entry.event_type == "defend":
            return f"Guard active: +{entry.amount} AC until next turn"
        return ""

    def _consequence_text(self, entry: ShowcaseEntry) -> tuple[str, Color]:
        if entry.event_type == "skill_check" and entry.check_result is not None:
            detail = entry.outcome_title or entry.outcome_detail
            color = self._accent_color(entry)
            return detail, color
        if entry.event_type in ("attack_hit", "attack_crit"):
            if entry.damage_roll is not None and entry.attack_roll is not None:
                dr = entry.damage_roll
                rolls_str = "+".join(str(r) for r in dr.kept_rolls)
                mod_str = f"+{dr.modifier}" if dr.modifier > 0 else (str(dr.modifier) if dr.modifier < 0 else "")
                return f"-{entry.amount} DMG  ({rolls_str}{mod_str})", _GOLD if entry.event_type == "attack_crit" else _RED
            return f"-{entry.amount} DMG", _VIOLET if entry.attack_roll is None else _RED
        if entry.event_type == "attack_miss":
            return "No damage dealt", _TEXT_MUTED
        if entry.event_type == "heal":
            return f"+{entry.amount} HP restored", _GREEN
        if entry.event_type == "defend":
            return f"+{entry.amount} AC", _CYAN
        return "", _TEXT_MUTED

    @staticmethod
    def _regular_polygon(
        cx: int,
        cy: int,
        radius: int,
        sides: int,
        start_angle: float,
    ) -> list[tuple[int, int]]:
        return [
            (
                int(cx + radius * math.cos(start_angle + idx * math.tau / sides)),
                int(cy + radius * math.sin(start_angle + idx * math.tau / sides)),
            )
            for idx in range(sides)
        ]

    @staticmethod
    def _truncate(text: str, font: pygame.font.Font, max_width: int) -> str:
        if font.size(text)[0] <= max_width:
            return text
        ellipsis = "..."
        trimmed = text
        while trimmed and font.size(trimmed + ellipsis)[0] > max_width:
            trimmed = trimmed[:-1]
        return trimmed + ellipsis
