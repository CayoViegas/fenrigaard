"""Playable pygame-ce Character Creation scene backed by `fenrigaard.core.character_creation`."""

from __future__ import annotations

import random
from collections.abc import Callable

import pygame

from fenrigaard.core.character_creation import (
    POINT_BUY_BUDGET,
    POINT_BUY_COSTS,
    POINT_BUY_MAX,
    POINT_BUY_MIN,
    RolledAbilitySet,
    build_player_character,
    default_point_buy_scores,
    is_valid_point_buy,
    point_buy_remaining,
    roll_4d6_drop_lowest,
)
from fenrigaard.core.models import Action, ActionType, Combatant, GameData, Race, TargetSide
from fenrigaard.core.rules import Ability, AbilityScores
from fenrigaard.ui.assets import AssetProvider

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

_RANDOM_NAMES: tuple[str, ...] = (
    "Aric",
    "Kaelen",
    "Elowen",
    "Theron",
    "Mira",
    "Dorian",
    "Sable",
    "Vaelin",
    "Isolde",
    "Rowan",
    "Cassian",
    "Nyx",
    "Garrick",
    "Talia",
    "Orin",
    "Freya",
)
_ABILITIES: tuple[Ability, ...] = tuple(Ability)
_MAX_NAME_LENGTH = 22
_MAX_DT = 0.1


class CharCreationScene:
    """Thin pygame-ce presentation scene for building a level-1 D&D 5e hero."""

    def __init__(
        self,
        data: GameData,
        assets: AssetProvider,
        *,
        on_character_created: Callable[[Combatant], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        self.data = data
        self.assets = assets
        self.on_character_created = on_character_created
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size

        self.race_ids: tuple[str, ...] = tuple(data.races.keys())
        self.class_ids: tuple[str, ...] = tuple(
            class_id for class_id, cls in data.classes.items() if cls.playable
        )

        self.hero_name: str = _RANDOM_NAMES[0]
        self.name_focused: bool = False
        self.selected_race_id: str = self.race_ids[0]
        self.selected_class_id: str = (
            "fighter" if "fighter" in self.class_ids else self.class_ids[0]
        )

        # Ability allocation state
        self.mode: str = "point_buy"  # "point_buy" | "feeling_lucky"
        self.point_buy_scores: AbilityScores = default_point_buy_scores()
        self.rolled_set: RolledAbilitySet | None = None
        self.lucky_scores: dict[Ability, int] = {}
        self.lucky_rolls: dict[Ability, tuple[int, int, int, int]] = {}
        self.swap_source_ability: Ability | None = None

        # Scrolling support if more than 16 races are ever added via JSON
        self.race_scroll_row: int = 0
        self.race_panel_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        # Interactive rects rebuilt with layout
        self.name_input_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.random_name_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.race_button_rects: dict[str, pygame.Rect] = {}
        self.class_button_rects: dict[str, pygame.Rect] = {}
        self.point_buy_mode_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.lucky_mode_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.reset_points_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.reroll_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.ability_minus_rects: dict[Ability, pygame.Rect] = {}
        self.ability_plus_rects: dict[Ability, pygame.Rect] = {}
        self.ability_swap_rects: dict[Ability, pygame.Rect] = {}
        self.enter_tavern_button_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        self._hover_pos: tuple[int, int] = (-1, -1)
        self._cursor_blink: float = 0.0
        self._error_message: str = ""

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 32)
        self._font_heading = pygame.font.Font(None, 24)
        self._font_body = pygame.font.Font(None, 21)
        self._font_small = pygame.font.Font(None, 18)
        self._font_tiny = pygame.font.Font(None, 16)

        self._rebuild_layout()

    def current_base_abilities(self) -> AbilityScores:
        """Return the currently active base `AbilityScores` before racial bonuses."""
        if self.mode == "feeling_lucky" and len(self.lucky_scores) == len(_ABILITIES):
            return AbilityScores(
                STR=self.lucky_scores[Ability.STR],
                DEX=self.lucky_scores[Ability.DEX],
                CON=self.lucky_scores[Ability.CON],
                INT=self.lucky_scores[Ability.INT],
                WIS=self.lucky_scores[Ability.WIS],
                CHA=self.lucky_scores[Ability.CHA],
            )
        return self.point_buy_scores

    def can_submit(self) -> bool:
        """Return True when the current hero configuration can enter the Tavern."""
        if not self.hero_name.strip():
            return False
        if self.mode == "point_buy":
            return is_valid_point_buy(self.point_buy_scores)
        return len(self.lucky_scores) == len(_ABILITIES)

    def switch_to_point_buy(self) -> None:
        """Activate Point Buy (27 pts) mode."""
        self.mode = "point_buy"
        self.swap_source_ability = None
        self._error_message = ""

    def switch_to_feeling_lucky(self) -> None:
        """Activate 'Feeling Lucky' (4d6 drop lowest) mode, rolling if needed."""
        self.mode = "feeling_lucky"
        self.swap_source_ability = None
        self._error_message = ""
        if self.rolled_set is None:
            self.reroll_feeling_lucky()

    def reroll_feeling_lucky(self) -> None:
        """Roll a fresh 6x(4d6 drop lowest) ability set and assign it across abilities."""
        self.rolled_set = roll_4d6_drop_lowest(self.rng)
        self.lucky_scores = {
            ability: self.rolled_set.totals[idx]
            for idx, ability in enumerate(_ABILITIES)
        }
        self.lucky_rolls = {
            ability: self.rolled_set.rolls[idx]
            for idx, ability in enumerate(_ABILITIES)
        }
        self.swap_source_ability = None
        self._error_message = ""

    def adjust_point_buy(self, ability: Ability, delta: int) -> bool:
        """Increment or decrement one Point Buy ability score if within bounds & budget."""
        current = self.point_buy_scores.score(ability)
        candidate_val = current + delta
        if candidate_val < POINT_BUY_MIN or candidate_val > POINT_BUY_MAX:
            return False
        values = {ab.value: self.point_buy_scores.score(ab) for ab in _ABILITIES}
        values[ability.value] = candidate_val
        candidate = AbilityScores(**values)
        if not is_valid_point_buy(candidate):
            return False
        self.point_buy_scores = candidate
        self._error_message = ""
        return True

    def reset_point_buy(self) -> None:
        """Reset all Point Buy ability scores to 8 (27 remaining)."""
        self.point_buy_scores = default_point_buy_scores()
        self._error_message = ""

    def pick_random_name(self) -> None:
        """Pick a different random fantasy name for the hero."""
        choices = [n for n in _RANDOM_NAMES if n != self.hero_name]
        self.hero_name = self.rng.choice(choices) if choices else _RANDOM_NAMES[0]
        self._error_message = ""

    def submit_character(self) -> Combatant | None:
        """Validate and build the hero, invoking `on_character_created` on success."""
        if not self.can_submit():
            if not self.hero_name.strip():
                self._error_message = "Please enter a hero name before entering the Tavern."
            else:
                self._error_message = "Point Buy exceeds the 27-point budget."
            return None
        try:
            hero = build_player_character(
                name=self.hero_name,
                race_id=self.selected_race_id,
                class_id=self.selected_class_id,
                base_abilities=self.current_base_abilities(),
                data=self.data,
            )
        except ValueError as exc:
            self._error_message = str(exc)
            return None
        self._error_message = ""
        self.on_character_created(hero)
        return hero

    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle mouse and keyboard input for character creation."""
        if event.type == pygame.MOUSEMOTION:
            self._hover_pos = event.pos
            return

        if event.type == pygame.MOUSEWHEEL:
            if self.race_panel_rect.collidepoint(self._hover_pos):
                total_rows = (len(self.race_ids) + 1) // 2
                max_scroll = max(0, total_rows - 8)
                self.race_scroll_row = max(0, min(max_scroll, self.race_scroll_row - int(event.y)))
            return

        if event.type == pygame.KEYDOWN:
            if self.name_focused:
                if event.key == pygame.K_BACKSPACE:
                    self.hero_name = self.hero_name[:-1]
                    return
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.name_focused = False
                    return
                unicode_char = getattr(event, "unicode", "")
                if (
                    unicode_char
                    and unicode_char.isprintable()
                    and len(self.hero_name) < _MAX_NAME_LENGTH
                ):
                    self.hero_name += unicode_char
                    self._error_message = ""
                return

            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.submit_character()
                return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            self._hover_pos = pos

            if self.name_input_rect.collidepoint(pos):
                self.name_focused = True
                return
            self.name_focused = False

            if self.random_name_button_rect.collidepoint(pos):
                self.pick_random_name()
                return

            if self.enter_tavern_button_rect.collidepoint(pos):
                self.submit_character()
                return

            if self.point_buy_mode_rect.collidepoint(pos):
                self.switch_to_point_buy()
                return

            if self.lucky_mode_rect.collidepoint(pos):
                self.switch_to_feeling_lucky()
                return

            if self.mode == "point_buy":
                if self.reset_points_rect.collidepoint(pos):
                    self.reset_point_buy()
                    return
                for ability, rect in self.ability_minus_rects.items():
                    if rect.collidepoint(pos):
                        self.adjust_point_buy(ability, -1)
                        return
                for ability, rect in self.ability_plus_rects.items():
                    if rect.collidepoint(pos):
                        self.adjust_point_buy(ability, 1)
                        return
            else:
                if self.reroll_button_rect.collidepoint(pos):
                    self.reroll_feeling_lucky()
                    return
                for ability, rect in self.ability_swap_rects.items():
                    if rect.collidepoint(pos):
                        self._handle_lucky_swap_click(ability)
                        return

            for race_id, rect in self.race_button_rects.items():
                if rect.collidepoint(pos):
                    self.selected_race_id = race_id
                    return

            for class_id, rect in self.class_button_rects.items():
                if rect.collidepoint(pos):
                    self.selected_class_id = class_id
                    return

    def update(self, dt: float) -> None:
        """Advance subtle UI animations (name input cursor blink)."""
        clamped_dt = max(0.0, min(float(dt), _MAX_DT))
        self._cursor_blink = (self._cursor_blink + clamped_dt) % 1.0

    def render(self, surface: pygame.Surface) -> None:
        """Render the full Character Creation screen onto `surface`."""
        if surface.get_size() != self.screen_size:
            self.screen_size = surface.get_size()
        self._rebuild_layout()

        surface.fill(_BG_COLOR)
        self._draw_top_bar(surface)
        self._draw_race_panel(surface)
        self._draw_class_panel(surface)
        self._draw_abilities_panel(surface)
        self._draw_preview_panel(surface)
        self._draw_bottom_bar(surface)

    def _handle_lucky_swap_click(self, ability: Ability) -> None:
        if self.swap_source_ability is None:
            self.swap_source_ability = ability
            return
        if self.swap_source_ability == ability:
            self.swap_source_ability = None
            return
        src = self.swap_source_ability
        self.lucky_scores[src], self.lucky_scores[ability] = (
            self.lucky_scores[ability],
            self.lucky_scores[src],
        )
        self.lucky_rolls[src], self.lucky_rolls[ability] = (
            self.lucky_rolls[ability],
            self.lucky_rolls[src],
        )
        self.swap_source_ability = None

    def _rebuild_layout(self) -> None:
        width, height = self.screen_size
        margin = 18

        # Top bar (name input + random button)
        top_y = 12
        top_h = 56
        rand_w = 132
        input_w = 240
        self.random_name_button_rect = pygame.Rect(
            width - margin - rand_w - 10, top_y + 11, rand_w, 34
        )
        self.name_input_rect = pygame.Rect(
            self.random_name_button_rect.left - input_w - 10, top_y + 11, input_w, 34
        )

        # 3 main columns
        content_top = top_y + top_h + 10
        bottom_h = 56
        content_bottom = height - bottom_h - 14
        content_h = max(420, content_bottom - content_top)

        left_w = 414
        center_w = 436
        right_w = max(300, width - margin * 2 - left_w - center_w - 24)

        left_x = margin
        center_x = left_x + left_w + 12
        right_x = center_x + center_w + 12

        # Race panel (top-left)
        race_h = 286
        self.race_panel_rect = pygame.Rect(left_x, content_top, left_w, race_h)
        self.race_button_rects.clear()
        cols = 2
        gap_x, gap_y = 6, 4
        cell_w = (left_w - 24 - gap_x * (cols - 1)) // cols
        cell_h = 26
        visible_rows = 8
        start_idx = self.race_scroll_row * cols
        visible_races = self.race_ids[start_idx : start_idx + visible_rows * cols]
        for idx, race_id in enumerate(visible_races):
            row, col = divmod(idx, cols)
            rx = left_x + 12 + col * (cell_w + gap_x)
            ry = content_top + 40 + row * (cell_h + gap_y)
            self.race_button_rects[race_id] = pygame.Rect(rx, ry, cell_w, cell_h)

        # Class panel (bottom-left)
        class_top = content_top + race_h + 10
        class_h = max(210, content_bottom - class_top)
        self._class_panel_rect = pygame.Rect(left_x, class_top, left_w, class_h)
        self.class_button_rects.clear()
        c_cols = 3
        c_gap_x, c_gap_y = 6, 6
        c_cell_w = (left_w - 24 - c_gap_x * (c_cols - 1)) // c_cols
        c_rows = max(1, (len(self.class_ids) + c_cols - 1) // c_cols)
        c_cell_h = min(48, max(36, (class_h - 52 - c_gap_y * (c_rows - 1)) // c_rows))
        for idx, class_id in enumerate(self.class_ids):
            row, col = divmod(idx, c_cols)
            cx = left_x + 12 + col * (c_cell_w + c_gap_x)
            cy = class_top + 40 + row * (c_cell_h + c_gap_y)
            self.class_button_rects[class_id] = pygame.Rect(cx, cy, c_cell_w, c_cell_h)

        # Center abilities panel
        self._abilities_panel_rect = pygame.Rect(center_x, content_top, center_w, content_h)
        mode_y = content_top + 40
        mode_w = (center_w - 30) // 2
        self.point_buy_mode_rect = pygame.Rect(center_x + 12, mode_y, mode_w, 34)
        self.lucky_mode_rect = pygame.Rect(center_x + 18 + mode_w, mode_y, mode_w, 34)

        ctrl_y = mode_y + 42
        self.reset_points_rect = pygame.Rect(center_x + center_w - 98, ctrl_y, 86, 28)
        self.reroll_button_rect = pygame.Rect(center_x + center_w - 122, ctrl_y, 110, 28)

        self.ability_minus_rects.clear()
        self.ability_plus_rects.clear()
        self.ability_swap_rects.clear()
        table_top = ctrl_y + 56
        row_h = 48
        row_gap = 6
        for idx, ability in enumerate(_ABILITIES):
            ry = table_top + idx * (row_h + row_gap)
            self.ability_minus_rects[ability] = pygame.Rect(center_x + 92, ry + 9, 30, 30)
            self.ability_plus_rects[ability] = pygame.Rect(center_x + 164, ry + 9, 30, 30)
            self.ability_swap_rects[ability] = pygame.Rect(center_x + 12, ry, center_w - 24, row_h)

        # Right preview panel
        self._preview_panel_rect = pygame.Rect(right_x, content_top, right_w, content_h)

        # Bottom bar
        bottom_y = height - bottom_h - 10
        self._bottom_bar_rect = pygame.Rect(margin, bottom_y, width - margin * 2, bottom_h)
        self.enter_tavern_button_rect = pygame.Rect(
            self._bottom_bar_rect.right - 252, bottom_y + 7, 240, 42
        )

    def _draw_top_bar(self, surface: pygame.Surface) -> None:
        width, _ = self.screen_size
        bar_rect = pygame.Rect(18, 12, width - 36, 56)
        pygame.draw.rect(surface, _PANEL_BG, bar_rect, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar_rect, width=1, border_radius=10)

        title = self._font_title.render("Create Your Level 1 Hero", True, _GOLD)
        surface.blit(title, (bar_rect.x + 16, bar_rect.y + 16))

        label = self._font_body.render("Hero Name:", True, _TEXT_MUTED)
        surface.blit(
            label,
            (self.name_input_rect.left - label.get_width() - 10, self.name_input_rect.y + 8),
        )

        # Name input box
        input_border = _GOLD if self.name_focused else _PANEL_BORDER
        pygame.draw.rect(surface, (20, 24, 34), self.name_input_rect, border_radius=6)
        pygame.draw.rect(
            surface, input_border, self.name_input_rect, width=2 if self.name_focused else 1, border_radius=6
        )
        display_name = self.hero_name
        if self.name_focused and self._cursor_blink < 0.5:
            display_name += "|"
        if display_name:
            name_surf = self._font_body.render(display_name, True, _TEXT_PRIMARY)
        else:
            name_surf = self._font_body.render("Type hero name...", True, _TEXT_MUTED)
        surface.blit(name_surf, (self.name_input_rect.x + 10, self.name_input_rect.y + 8))

        # Random Name button
        hovered = self.random_name_button_rect.collidepoint(self._hover_pos)
        bg = _BUTTON_HOVER if hovered else _BUTTON_BG
        pygame.draw.rect(surface, bg, self.random_name_button_rect, border_radius=6)
        pygame.draw.rect(
            surface, _CYAN if hovered else _PANEL_BORDER, self.random_name_button_rect, width=1, border_radius=6
        )
        rand_surf = self._font_small.render("Random Name", True, _TEXT_PRIMARY)
        surface.blit(
            rand_surf,
            (
                self.random_name_button_rect.centerx - rand_surf.get_width() // 2,
                self.random_name_button_rect.centery - rand_surf.get_height() // 2,
            ),
        )

    def _draw_race_panel(self, surface: pygame.Surface) -> None:
        panel = self.race_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        hdr = self._font_heading.render(f"1. Race ({len(self.race_ids)})", True, _GOLD)
        surface.blit(hdr, (panel.x + 12, panel.y + 10))

        selected_race = self.data.races[self.selected_race_id]
        bonus_text = self._format_race_bonuses(selected_race)
        bonus_surf = self._font_small.render(bonus_text, True, _CYAN)
        surface.blit(bonus_surf, (panel.right - bonus_surf.get_width() - 12, panel.y + 13))

        for race_id, rect in self.race_button_rects.items():
            race = self.data.races[race_id]
            is_selected = race_id == self.selected_race_id
            is_hovered = rect.collidepoint(self._hover_pos)
            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if is_hovered else _BUTTON_BG)
            border = _GOLD if is_selected else (_CYAN if is_hovered else _PANEL_BORDER)
            pygame.draw.rect(surface, bg, rect, border_radius=6)
            pygame.draw.rect(surface, border, rect, width=2 if is_selected else 1, border_radius=6)

            name_txt = self._truncate_text(race.name, self._font_small, rect.width - 12)
            name_surf = self._font_small.render(
                name_txt, True, _TEXT_PRIMARY if is_selected else (216, 222, 236)
            )
            surface.blit(name_surf, (rect.x + 8, rect.centery - name_surf.get_height() // 2))

    def _draw_class_panel(self, surface: pygame.Surface) -> None:
        panel = self._class_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        hdr = self._font_heading.render(f"2. Class ({len(self.class_ids)})", True, _GOLD)
        surface.blit(hdr, (panel.x + 12, panel.y + 10))

        selected_cls = self.data.classes[self.selected_class_id]
        meta = self._font_small.render(
            f"Hit Die d{selected_cls.hit_die}  |  AC {selected_cls.base_ac}",
            True,
            _CYAN,
        )
        surface.blit(meta, (panel.right - meta.get_width() - 12, panel.y + 13))

        for class_id, rect in self.class_button_rects.items():
            cls = self.data.classes[class_id]
            is_selected = class_id == self.selected_class_id
            is_hovered = rect.collidepoint(self._hover_pos)
            bg = _BUTTON_SELECTED if is_selected else (_BUTTON_HOVER if is_hovered else _BUTTON_BG)
            border = _GOLD if is_selected else (_CYAN if is_hovered else _PANEL_BORDER)
            pygame.draw.rect(surface, bg, rect, border_radius=7)
            pygame.draw.rect(surface, border, rect, width=2 if is_selected else 1, border_radius=7)

            sprite_dim = min(30, rect.height - 10)
            sprite = self.assets.get_sprite(cls.sprite_id, (sprite_dim, sprite_dim))
            surface.blit(sprite, (rect.x + 6, rect.centery - sprite_dim // 2))

            tx = rect.x + sprite_dim + 12
            name_surf = self._font_small.render(cls.name, True, _TEXT_PRIMARY)
            sub_surf = self._font_tiny.render(f"d{cls.hit_die} / AC {cls.base_ac}", True, _TEXT_MUTED)
            surface.blit(name_surf, (tx, rect.y + 7))
            surface.blit(sub_surf, (tx, rect.y + 24))

    def _draw_abilities_panel(self, surface: pygame.Surface) -> None:
        panel = self._abilities_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        hdr = self._font_heading.render("3. Ability Scores", True, _GOLD)
        surface.blit(hdr, (panel.x + 12, panel.y + 10))

        # Mode toggle buttons
        self._draw_mode_button(
            surface,
            self.point_buy_mode_rect,
            "Point Buy (27 pts)",
            selected=(self.mode == "point_buy"),
        )
        self._draw_mode_button(
            surface,
            self.lucky_mode_rect,
            "Feeling Lucky (4d6)",
            selected=(self.mode == "feeling_lucky"),
        )

        # Mode-specific status & action button
        ctrl_y = self.reset_points_rect.y
        if self.mode == "point_buy":
            remaining = point_buy_remaining(self.point_buy_scores)
            rem_color = _GREEN if remaining == 0 else (_GOLD if remaining > 0 else _RED)
            rem_surf = self._font_body.render(
                f"Remaining Points: {remaining} / {POINT_BUY_BUDGET}", True, rem_color
            )
            surface.blit(rem_surf, (panel.x + 14, ctrl_y + 5))

            hovered = self.reset_points_rect.collidepoint(self._hover_pos)
            pygame.draw.rect(
                surface, _BUTTON_HOVER if hovered else _BUTTON_BG, self.reset_points_rect, border_radius=6
            )
            pygame.draw.rect(
                surface, _CYAN if hovered else _PANEL_BORDER, self.reset_points_rect, width=1, border_radius=6
            )
            rst = self._font_small.render("Reset", True, _TEXT_PRIMARY)
            surface.blit(
                rst,
                (
                    self.reset_points_rect.centerx - rst.get_width() // 2,
                    self.reset_points_rect.centery - rst.get_height() // 2,
                ),
            )
        else:
            if self.swap_source_ability is not None:
                hint_txt = f"Click another ability to swap with {self.swap_source_ability.value}"
                hint_color = _GOLD
            else:
                hint_txt = "Click two abilities to swap rolled scores"
                hint_color = _TEXT_MUTED
            hint_surf = self._font_small.render(hint_txt, True, hint_color)
            surface.blit(hint_surf, (panel.x + 14, ctrl_y + 7))

            hovered = self.reroll_button_rect.collidepoint(self._hover_pos)
            pygame.draw.rect(
                surface, _BUTTON_HOVER if hovered else _BUTTON_BG, self.reroll_button_rect, border_radius=6
            )
            pygame.draw.rect(
                surface, _GOLD if hovered else _PANEL_BORDER, self.reroll_button_rect, width=1, border_radius=6
            )
            rr = self._font_small.render("Re-roll 4d6", True, _GOLD)
            surface.blit(
                rr,
                (
                    self.reroll_button_rect.centerx - rr.get_width() // 2,
                    self.reroll_button_rect.centery - rr.get_height() // 2,
                ),
            )

        # Column headers
        col_hdr_y = ctrl_y + 34
        surface.blit(self._font_tiny.render("ABILITY", True, _TEXT_MUTED), (panel.x + 20, col_hdr_y))
        base_hdr = "BASE (8-15)" if self.mode == "point_buy" else "4D6 ROLL -> BASE"
        surface.blit(self._font_tiny.render(base_hdr, True, _TEXT_MUTED), (panel.x + 96, col_hdr_y))
        surface.blit(self._font_tiny.render("RACIAL", True, _TEXT_MUTED), (panel.x + 256, col_hdr_y))
        surface.blit(self._font_tiny.render("FINAL (MOD)", True, _TEXT_MUTED), (panel.x + 324, col_hdr_y))

        # 6 Ability rows
        base_scores = self.current_base_abilities()
        race = self.data.races[self.selected_race_id]
        final_scores = base_scores.with_bonuses(race.ability_bonuses)
        remaining_pts = (
            point_buy_remaining(self.point_buy_scores) if self.mode == "point_buy" else 0
        )

        for ability in _ABILITIES:
            row_rect = self.ability_swap_rects[ability]
            is_swap_src = self.mode == "feeling_lucky" and self.swap_source_ability == ability
            is_row_hover = self.mode == "feeling_lucky" and row_rect.collidepoint(self._hover_pos)

            row_bg = _BUTTON_SELECTED if is_swap_src else (_BUTTON_HOVER if is_row_hover else _CARD_BG)
            row_border = _GOLD if is_swap_src else (_CYAN if is_row_hover else _PANEL_BORDER)
            pygame.draw.rect(surface, row_bg, row_rect, border_radius=7)
            pygame.draw.rect(surface, row_border, row_rect, width=2 if is_swap_src else 1, border_radius=7)

            # Ability name
            ab_surf = self._font_heading.render(ability.value, True, _GOLD if is_swap_src else _TEXT_PRIMARY)
            surface.blit(ab_surf, (row_rect.x + 12, row_rect.centery - ab_surf.get_height() // 2))

            base_val = base_scores.score(ability)
            if self.mode == "point_buy":
                minus_rect = self.ability_minus_rects[ability]
                plus_rect = self.ability_plus_rects[ability]
                can_minus = base_val > POINT_BUY_MIN
                next_cost = (
                    POINT_BUY_COSTS[base_val + 1] - POINT_BUY_COSTS[base_val]
                    if base_val < POINT_BUY_MAX
                    else 99
                )
                can_plus = base_val < POINT_BUY_MAX and next_cost <= remaining_pts

                self._draw_stepper_button(surface, minus_rect, "-", enabled=can_minus)
                val_surf = self._font_heading.render(str(base_val), True, _TEXT_PRIMARY)
                surface.blit(
                    val_surf,
                    (
                        (minus_rect.right + plus_rect.left) // 2 - val_surf.get_width() // 2,
                        row_rect.centery - val_surf.get_height() // 2,
                    ),
                )
                self._draw_stepper_button(surface, plus_rect, "+", enabled=can_plus)

                cost_hint = f"+{next_cost}pt" if base_val < POINT_BUY_MAX else "MAX"
                hint_surf = self._font_tiny.render(cost_hint, True, _TEXT_MUTED)
                surface.blit(hint_surf, (plus_rect.right + 6, row_rect.centery - hint_surf.get_height() // 2))
            else:
                dice = self.lucky_rolls.get(ability, (0, 0, 0, 0))
                dice_str = ",".join(str(d) for d in sorted(dice, reverse=True))
                roll_surf = self._font_small.render(f"[{dice_str}] -> {base_val}", True, _CYAN)
                surface.blit(roll_surf, (panel.x + 92, row_rect.centery - roll_surf.get_height() // 2))

            # Racial bonus
            bonus = race.ability_bonuses.get(ability, 0)
            bonus_str = f"+{bonus}" if bonus > 0 else "—"
            bonus_color = _GREEN if bonus > 0 else _TEXT_MUTED
            b_surf = self._font_body.render(bonus_str, True, bonus_color)
            surface.blit(b_surf, (panel.x + 266, row_rect.centery - b_surf.get_height() // 2))

            # Final score & modifier
            final_val = final_scores.score(ability)
            mod = final_scores.modifier(ability)
            mod_str = f"{final_val} ({mod:+d})"
            mod_color = _GREEN if mod > 0 else (_RED if mod < 0 else _TEXT_PRIMARY)
            m_surf = self._font_heading.render(mod_str, True, mod_color)
            surface.blit(m_surf, (panel.x + 324, row_rect.centery - m_surf.get_height() // 2))

        # Race lore description at bottom of center panel
        desc_y = panel.bottom - 52
        desc_lines = self._wrap_text(
            f"{race.name}: {race.description}", self._font_small, panel.width - 28
        )
        for line in desc_lines[:2]:
            l_surf = self._font_small.render(line, True, _TEXT_MUTED)
            surface.blit(l_surf, (panel.x + 14, desc_y))
            desc_y += 20

    def _draw_preview_panel(self, surface: pygame.Surface) -> None:
        panel = self._preview_panel_rect
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=1, border_radius=10)

        hdr = self._font_heading.render("Hero Summary", True, _GOLD)
        surface.blit(hdr, (panel.x + 14, panel.y + 10))

        race = self.data.races[self.selected_race_id]
        cls = self.data.classes[self.selected_class_id]
        base_scores = self.current_base_abilities()
        final_scores = base_scores.with_bonuses(race.ability_bonuses)
        con_mod = final_scores.modifier(Ability.CON)
        dex_mod = final_scores.modifier(Ability.DEX)
        max_hp = max(1, cls.hit_die + con_mod + race.hp_bonus)

        # Sprite + Name header
        sprite = self.assets.get_sprite(cls.sprite_id, (84, 84))
        surface.blit(sprite, (panel.x + 14, panel.y + 42))

        info_x = panel.x + 110
        info_w = panel.right - info_x - 12
        display_name = self.hero_name.strip() or "(Unnamed Hero)"
        name_surf = self._font_title.render(
            self._truncate_text(display_name, self._font_title, info_w), True, _TEXT_PRIMARY
        )
        sub_surf = self._font_body.render(f"Level 1 {race.name} {cls.name}", True, _CYAN)
        surface.blit(name_surf, (info_x, panel.y + 46))
        surface.blit(sub_surf, (info_x, panel.y + 78))

        saves_str = ", ".join(ab.value for ab in cls.proficient_abilities)
        saves_surf = self._font_small.render(f"Saves: {saves_str}", True, _TEXT_MUTED)
        surface.blit(saves_surf, (info_x, panel.y + 104))

        # Key combat stat boxes (HP, AC, Init)
        stat_y = panel.y + 140
        stat_gap = 8
        stat_w = (panel.width - 28 - stat_gap * 2) // 3
        hp_sub = f"d{cls.hit_die} {con_mod:+d}" + (f" +{race.hp_bonus}" if race.hp_bonus else "")
        self._draw_stat_box(surface, pygame.Rect(panel.x + 14, stat_y, stat_w, 62), "MAX HP", str(max_hp), hp_sub, _GREEN)
        self._draw_stat_box(
            surface,
            pygame.Rect(panel.x + 14 + stat_w + stat_gap, stat_y, stat_w, 62),
            "ARMOR CLASS",
            str(cls.base_ac),
            "Base AC",
            _CYAN,
        )
        self._draw_stat_box(
            surface,
            pygame.Rect(panel.x + 14 + (stat_w + stat_gap) * 2, stat_y, stat_w, 62),
            "INITIATIVE",
            f"{dex_mod:+d}",
            "DEX mod",
            _GOLD,
        )

        # Class description
        desc_y = stat_y + 74
        for line in self._wrap_text(cls.description, self._font_small, panel.width - 28)[:2]:
            d_surf = self._font_small.render(line, True, _TEXT_MUTED)
            surface.blit(d_surf, (panel.x + 14, desc_y))
            desc_y += 20

        # Starting Actions list
        act_y = desc_y + 12
        act_hdr = self._font_heading.render("Starting Actions", True, _GOLD)
        surface.blit(act_hdr, (panel.x + 14, act_y))
        act_y += 28

        for action_id in cls.action_ids:
            action = self.data.actions[action_id]
            card = pygame.Rect(panel.x + 14, act_y, panel.width - 28, 56)
            pygame.draw.rect(surface, _CARD_BG, card, border_radius=7)
            pygame.draw.rect(surface, _PANEL_BORDER, card, width=1, border_radius=7)

            title = self._font_body.render(action.name, True, _TEXT_PRIMARY)
            tag = self._font_tiny.render(self._format_action_summary(action), True, _CYAN)
            surface.blit(title, (card.x + 10, card.y + 7))
            surface.blit(tag, (card.right - tag.get_width() - 10, card.y + 9))

            desc_txt = self._truncate_text(action.description, self._font_tiny, card.width - 20)
            desc_surf = self._font_tiny.render(desc_txt, True, _TEXT_MUTED)
            surface.blit(desc_surf, (card.x + 10, card.y + 31))
            act_y += 64

    def _draw_bottom_bar(self, surface: pygame.Surface) -> None:
        bar = self._bottom_bar_rect
        pygame.draw.rect(surface, _PANEL_BG, bar, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, bar, width=1, border_radius=10)

        if self._error_message:
            msg_surf = self._font_body.render(self._error_message, True, _RED)
        elif not self.hero_name.strip():
            msg_surf = self._font_body.render("Enter a Hero Name to continue.", True, _AMBER)
        else:
            msg_surf = self._font_small.render(
                "Choose Race, Class & Ability Scores, then enter the Tavern with your party of four.",
                True,
                _TEXT_MUTED,
            )
        surface.blit(msg_surf, (bar.x + 16, bar.centery - msg_surf.get_height() // 2))

        can_go = self.can_submit()
        btn = self.enter_tavern_button_rect
        hovered = can_go and btn.collidepoint(self._hover_pos)
        if can_go:
            bg = (58, 128, 82) if hovered else (44, 102, 66)
            border = _GOLD
            fg = _TEXT_PRIMARY
        else:
            bg = _BUTTON_DISABLED
            border = _PANEL_BORDER
            fg = _TEXT_MUTED

        pygame.draw.rect(surface, bg, btn, border_radius=8)
        pygame.draw.rect(surface, border, btn, width=2 if can_go else 1, border_radius=8)
        label = self._font_heading.render("Enter Tavern  [Enter]", True, fg)
        surface.blit(
            label,
            (btn.centerx - label.get_width() // 2, btn.centery - label.get_height() // 2),
        )

    def _draw_mode_button(
        self, surface: pygame.Surface, rect: pygame.Rect, text: str, *, selected: bool
    ) -> None:
        hovered = rect.collidepoint(self._hover_pos)
        bg = _BUTTON_SELECTED if selected else (_BUTTON_HOVER if hovered else _BUTTON_BG)
        border = _GOLD if selected else (_CYAN if hovered else _PANEL_BORDER)
        pygame.draw.rect(surface, bg, rect, border_radius=7)
        pygame.draw.rect(surface, border, rect, width=2 if selected else 1, border_radius=7)
        lbl = self._font_small.render(text, True, _TEXT_PRIMARY if selected else _TEXT_MUTED)
        surface.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))

    def _draw_stepper_button(
        self, surface: pygame.Surface, rect: pygame.Rect, text: str, *, enabled: bool
    ) -> None:
        hovered = enabled and rect.collidepoint(self._hover_pos)
        bg = _BUTTON_HOVER if hovered else (_BUTTON_BG if enabled else _BUTTON_DISABLED)
        border = _CYAN if hovered else _PANEL_BORDER
        fg = _TEXT_PRIMARY if enabled else _TEXT_MUTED
        pygame.draw.rect(surface, bg, rect, border_radius=6)
        pygame.draw.rect(surface, border, rect, width=1, border_radius=6)
        lbl = self._font_heading.render(text, True, fg)
        surface.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))

    def _draw_stat_box(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        value: str,
        sub: str,
        accent: Color,
    ) -> None:
        pygame.draw.rect(surface, _CARD_BG, rect, border_radius=8)
        pygame.draw.rect(surface, _PANEL_BORDER, rect, width=1, border_radius=8)
        l_surf = self._font_tiny.render(label, True, _TEXT_MUTED)
        v_surf = self._font_title.render(value, True, accent)
        s_surf = self._font_tiny.render(sub, True, _TEXT_MUTED)
        surface.blit(l_surf, (rect.centerx - l_surf.get_width() // 2, rect.y + 5))
        surface.blit(v_surf, (rect.centerx - v_surf.get_width() // 2, rect.y + 20))
        surface.blit(s_surf, (rect.centerx - s_surf.get_width() // 2, rect.bottom - 16))

    def _format_race_bonuses(self, race: Race) -> str:
        parts = [f"+{val} {ab.value}" for ab, val in race.ability_bonuses.items()]
        if race.hp_bonus > 0:
            parts.append(f"+{race.hp_bonus} HP")
        return ", ".join(parts)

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
