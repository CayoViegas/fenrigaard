"""Combat on the map: highlights, turn order, action bar, log, dice, and animation.

Rules live in `core.turns` and `core.battle`, which resolve instantly. The HUD keeps
its own picture of the fight and catches it up one beat at a time: a step, a die roll,
an effect. It draws on the map through `ExplorationScene.draw_battle` and never steps
or interacts with exploration, whose grid holds combatant ids until the fight is over.
"""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import pygame

from fenrigaard.core import turns
from fenrigaard.core.battle import (
    DASH,
    LEAVE,
    MOVE,
    ComputerStep,
    MapBattle,
    computer_turn,
    is_computer_controlled,
)
from fenrigaard.core.grid import Position
from fenrigaard.core.maps import MapData
from fenrigaard.core.models import (
    ActionCost,
    ActionType,
    Combatant,
    CombatEvent,
    CombatOutcome,
    GameData,
    TargetSide,
)
from fenrigaard.core.pathfinding import Move, chebyshev
from fenrigaard.ui.character_sprites import FRAME_HEIGHT, FRAME_WIDTH
from fenrigaard.ui.dice_showcase import DiceShowcase, FloatingPopup
from fenrigaard.ui.exploration_scene import (
    STEP_DURATION,
    TILE_SIZE,
    WORLD_SCALE,
    Actor,
    ExplorationScene,
)

Color = tuple[int, int, int]

_PANEL_BG: Color = (31, 36, 49)
_PANEL_BORDER: Color = (58, 67, 89)
_BUTTON_BG: Color = (44, 52, 72)
_BUTTON_HOVER: Color = (58, 70, 96)
_BUTTON_SELECTED: Color = (60, 84, 124)
_BUTTON_OFF: Color = (34, 38, 50)
_TEXT_PRIMARY: Color = (238, 242, 249)
_TEXT_MUTED: Color = (154, 166, 188)
_TEXT_OFF: Color = (100, 108, 126)
_GOLD: Color = (234, 186, 74)
_GREEN: Color = (68, 194, 102)
_AMBER: Color = (224, 162, 54)
_RED: Color = (224, 86, 86)
_CYAN: Color = (88, 174, 255)
_TEAM_COLORS: dict[str, Color] = {"party": _CYAN, "ally": _GREEN, "enemy": _RED}

_TOP_HEIGHT = 92
_BOTTOM_HEIGHT = 168
_PANEL_TOP = 720 - _BOTTOM_HEIGHT
_MAX_DT = 0.1
_COMPUTER_DELAY = 0.45
_BEAT_PAUSE = 0.2
_INPUT_LOCK = 0.3
_FLASH = 0.45
_PAN_SPEED = 420.0  # World pixels per second.

_DASH = "dash"
_DISENGAGE = "disengage"
_REVIVE = "revive"
_EXTRA_LABELS = {_DASH: "Dash", _DISENGAGE: "Disengage", _REVIVE: "Revive"}

_PAN_KEYS: dict[int, tuple[int, int]] = {
    pygame.K_UP: (0, -1), pygame.K_w: (0, -1),
    pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1),
    pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0),
    pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0),
}
_CONFIRM_KEYS = (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER)


@dataclass
class _Figure:
    """One creature as currently shown, which may lag behind the simulation."""

    actor: Actor
    hp: int
    present: bool = True
    flash: float = 0.0
    flash_color: Color = _RED


@dataclass
class _Walk:
    actor_id: str
    start: Position
    end: Position


@dataclass
class _Strike:
    """One rolled resolution, shown with the die before its effects appear."""

    events: tuple[CombatEvent, ...]
    applied: bool = False


@dataclass
class _Effect:
    """Events with nothing to roll."""

    events: tuple[CombatEvent, ...]
    actor_id: str
    leaves: bool = False


@dataclass
class _Pause:
    seconds: float


_Beat = _Walk | _Strike | _Effect | _Pause


class CombatHud:
    """Play one `MapBattle` on the map view; `on_finished` gets the outcome once."""

    def __init__(
        self,
        view: ExplorationScene,
        map_battle: MapBattle,
        map_data: MapData,
        data: GameData,
        *,
        on_finished: Callable[[CombatOutcome], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
        roll_duration: float = 0.85,
        impact_delay: float = 0.15,
    ) -> None:
        self.view = view
        self.map_battle = map_battle
        self.battle = map_battle.battle
        self.data = data
        self.on_finished = on_finished
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size
        self.showcase = DiceShowcase(roll_duration=roll_duration, impact_delay=impact_delay)

        npc_sprites = {npc.id: npc.sprite_id for npc in map_data.npcs}
        self._figures: dict[str, _Figure] = {}
        for cid, position in self.battle.positions.items():
            sprite_id = npc_sprites.get(
                map_battle.npc_ids.get(cid, ""), self._combatant(cid).sprite_id
            )
            actor = Actor(sprite_id, position, position)
            self._figures[cid] = _Figure(actor, self._combatant(cid).hp)
        for cid, figure in self._figures.items():
            self._face_nearest_foe(cid, figure)

        self.log: list[tuple[str, Color]] = [
            (event.message, _TEXT_MUTED) for event in self.battle.combat.log
        ]
        self.popups: list[FloatingPopup] = []
        self.selected: str | None = None
        self.shown_id = ""
        self.button_rects: dict[str, pygame.Rect] = {}
        self.end_turn_rect = pygame.Rect(0, 0, 0, 0)
        self.continue_rect = pygame.Rect(0, 0, 0, 0)

        self._round = self.battle.combat.round_number
        self._queue: deque[_Beat] = deque()
        self._beat: _Beat | None = None
        self._dirty = False
        self._finished = False
        self._reach: dict[Position, Move] = {}
        self._hover: tuple[int, int] = (-1, -1)
        self._held: set[int] = set()
        self._log_scroll = 0
        self._log_lines: list[tuple[str, Color]] = []  # The log, wrapped as it grows.
        self._logged = 0
        self._wait = 0.0
        self._lock = 0.0
        self._walk_time = 0.0
        self._clock = 0.0
        self._focus = pygame.Vector2()
        self._goal = pygame.Vector2()

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_title = pygame.font.Font(None, 56)
        self._font_heading = pygame.font.Font(None, 30)
        self._font_body = pygame.font.Font(None, 22)
        self._font_small = pygame.font.Font(None, 19)
        self._font_tiny = pygame.font.Font(None, 17)
        self._font_popup = pygame.font.Font(None, 32)

        self._settle()
        self._focus.update(self._goal)
        self._apply_camera()

    # -- public queries ---------------------------------------------------

    @property
    def is_busy(self) -> bool:
        """True while something is still being animated or revealed."""
        return self._dirty or self._beat is not None or bool(self._queue)

    @property
    def can_command(self) -> bool:
        """True when the player may give orders to a party member."""
        return (
            not self.is_busy
            and self.battle.combat.outcome is CombatOutcome.ONGOING
            and not is_computer_controlled(self.map_battle)
        )

    @property
    def wants_escape(self) -> bool:
        """True while Escape would cancel a selection instead of opening a menu."""
        return self.can_command and self.selected is not None

    @property
    def choices(self) -> tuple[str, ...]:
        """Action bar entries of the shown creature, in number key order."""
        return (*self._combatant(self.shown_id).action_ids, _DASH, _DISENGAGE, _REVIVE)

    def tile_screen_position(self, tile: Position) -> tuple[int, int]:
        return self.view.tile_screen_position(tile)

    def shown_hp(self, combatant_id: str) -> int:
        return self._figures[combatant_id].hp

    def release_keys(self) -> None:
        """Forget held keys, whose release may never arrive (a menu opened over the fight)."""
        self._held.clear()

    # -- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEMOTION:
            self._hover = event.pos
        elif event.type == pygame.MOUSEWHEEL:
            self._log_scroll = max(0, self._log_scroll + event.y)
        elif event.type == pygame.KEYUP:
            self._held.discard(event.key)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.release_keys()
        elif event.type == pygame.KEYDOWN:
            self._on_key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self._hover = event.pos
            if event.button == 1:
                self._on_click(event.pos)
            elif event.button == 3 and self.can_command:
                self.selected = None

    def _on_key(self, key: int) -> None:
        if self.showcase.is_active:
            if key in _CONFIRM_KEYS:
                self.showcase.advance()
        elif self._is_over:
            if key in _CONFIRM_KEYS:
                self._finish()
        elif key in _PAN_KEYS:
            self._held.add(key)
        elif not self.can_command:
            return
        elif pygame.K_1 <= key <= pygame.K_9:
            index = key - pygame.K_1
            if index < len(self.choices):
                self._choose(self.choices[index])
        elif key == pygame.K_SPACE:
            self._end_turn()
        elif key == pygame.K_ESCAPE:
            self.selected = None

    def _on_click(self, position: tuple[int, int]) -> None:
        if self.showcase.is_active:
            if (
                not self.showcase.is_impact_ready
                or self.showcase.continue_button_rect.collidepoint(position)
            ):
                self.showcase.advance()
            return
        if self._is_over:
            if self.continue_rect.collidepoint(position):
                self._finish()
            return
        if not self.can_command:
            return
        for key, rect in self.button_rects.items():
            if rect.collidepoint(position):
                self._choose(key)
                return
        if self.end_turn_rect.collidepoint(position):
            self._end_turn()
            return
        if position[1] < _TOP_HEIGHT or position[1] >= _PANEL_TOP:
            return

        tile, creature = self._under(position)
        if creature is not None and self.selected is not None:
            reason = self._target_reason(creature)
            if reason is None:
                self._use_on(creature)
            else:
                self._say(reason, _AMBER)
        elif creature is not None:
            self._say("Pick an action first (number keys or the action bar).", _AMBER)
        elif tile in self._reach:
            self._move(tile)
        elif self.battle.grid.in_bounds(tile) and self.battle.grid.tile(tile).is_walkable:
            self._say("Too far to walk there this turn.", _AMBER)

    def _under(self, position: tuple[int, int]) -> tuple[Position, str | None]:
        """The tile and the creature (tile first, then sprite) under a window position."""
        world = self.view.camera.to_world(
            (position[0] // WORLD_SCALE, position[1] // WORLD_SCALE)
        )
        tile = (world[0] // TILE_SIZE, world[1] // TILE_SIZE)
        # Where creatures are shown: the simulation may already be further ahead.
        shown = {cid: f.actor for cid, f in self._figures.items() if f.present}
        for cid, actor in shown.items():
            if actor.end == tile:
                return tile, cid
        if tile not in self._reach:
            for cid, actor in shown.items():
                x, y = actor.pixel()
                sprite = pygame.Rect(x, y + TILE_SIZE - FRAME_HEIGHT, FRAME_WIDTH, FRAME_HEIGHT)
                if sprite.collidepoint(world):
                    return actor.end, cid
        return tile, None

    # -- commands ---------------------------------------------------------

    def _blocked_reason(self, key: str) -> str | None:
        """Why an action bar entry cannot be used at all right now."""
        if key == _REVIVE:
            if self.battle.turn.bonus_used:
                return "The bonus action was already used this turn."
            actor = turns.active(self.battle)
            if not any(
                not self._combatant(cid).is_alive
                and not turns.is_hostile(actor, self._combatant(cid))
                for cid in self.battle.positions
            ):
                return "No ally is down."
            return None
        if key in (_DASH, _DISENGAGE):
            return "The action was already used this turn." if self.battle.turn.action_used else None
        return turns.action_error(self.battle, key)

    def _target_reason(self, target_id: str) -> str | None:
        """Why the selected entry cannot be used on this creature, or None."""
        assert self.selected is not None
        if self.selected == _REVIVE:
            return turns.revive_error(self.battle, target_id)
        return turns.action_error(self.battle, self.selected) or turns.target_error(
            self.battle, self.selected, target_id
        )

    def _choose(self, key: str) -> None:
        reason = self._blocked_reason(key)
        if reason is not None:
            self._say(reason, _AMBER)
        elif key in (_DASH, _DISENGAGE):
            use = turns.dash if key == _DASH else turns.disengage
            self._enqueue(_Effect(tuple(use(self.battle)), self.shown_id))
            self.selected = None
        elif (
            self.selected == key
            and key != _REVIVE
            and self.data.actions[key].target_side is TargetSide.SELF
        ):
            self._use_on(self.shown_id)
        else:
            self.selected = key

    def _use_on(self, target_id: str) -> None:
        assert self.selected is not None
        actor = self._figures[self.shown_id]
        self._face(actor, self.battle.positions[target_id])
        if self.selected == _REVIVE:
            events = tuple(turns.revive(self.battle, target_id))
            self._enqueue(_Effect(events, self.shown_id))
        else:
            events = tuple(
                turns.perform_action(self.battle, self.selected, target_id, self.rng)
            )
            self._enqueue(_Strike(events))
        self.selected = None

    def _move(self, destination: Position) -> None:
        start = self.battle.positions[self.shown_id]
        result = turns.move(self.battle, destination, self.rng)
        self._queue_walk(self.shown_id, start, result.path, result.events)

    def _end_turn(self) -> None:
        if self._lock > 0.0:
            return
        turns.end_turn(self.battle)
        self._dirty = True

    def _finish(self) -> None:
        if not self._finished:
            self._finished = True
            self.on_finished(self.battle.combat.outcome)

    @property
    def _is_over(self) -> bool:
        return not self.is_busy and self.battle.combat.outcome is not CombatOutcome.ONGOING

    # -- beats ------------------------------------------------------------

    def _enqueue(self, *beats: _Beat) -> None:
        self._queue.extend(beats)
        self._dirty = True

    def _queue_walk(
        self,
        actor_id: str,
        start: Position,
        path: tuple[Position, ...],
        events: tuple[CombatEvent, ...],
    ) -> None:
        """Alternate steps with the opportunity attacks made while leaving each tile."""
        strikes: list[list[CombatEvent]] = []
        for event in events:
            if event.event_type == "opportunity_attack" or not strikes:
                strikes.append([])
            strikes[-1].append(event)

        here = start
        for step in (*path, None):
            self._enqueue(
                *(_Strike(tuple(s)) for s in strikes if s[0].position == here)
            )
            if step is not None:
                self._enqueue(_Walk(actor_id, here, step))
                here = step
        self._dirty = True

    def _queue_computer_turn(self) -> None:
        """Play the whole turn in the simulation, then show it beat by beat."""
        actor = turns.active(self.battle)
        steps: list[ComputerStep] = list(computer_turn(self.map_battle, self.rng))
        if not steps:
            self._say(f"{actor.name} holds position.", _TEXT_MUTED)
        for step in steps:
            if step.kind == MOVE:
                assert step.start is not None
                self._queue_walk(step.actor_id, step.start, step.path, step.events)
                self._enqueue(_Pause(_BEAT_PAUSE))
            elif step.kind == LEAVE:
                self._enqueue(_Effect((), step.actor_id, leaves=True))
            elif step.kind == DASH:
                self._enqueue(_Effect(step.events, step.actor_id))
            else:
                self._enqueue(_Strike(step.events))
        self._dirty = True

    def _start_beat(self, beat: _Beat) -> None:
        if isinstance(beat, _Walk):
            self._figures[beat.actor_id].actor.begin_step(beat.start, beat.end, 0.0)
        elif isinstance(beat, _Strike):
            self._start_strike(beat)
        elif isinstance(beat, _Effect):
            self._apply(beat.events)
            if beat.leaves:
                figure = self._figures[beat.actor_id]
                self._popup(beat.actor_id, "Fled!", _AMBER)
                self._say(f"{self._combatant(beat.actor_id).name} flees the fight.", _AMBER)
                figure.present = False

    def _start_strike(self, beat: _Strike) -> None:
        warning = beat.events[0] if beat.events[0].event_type == "opportunity_attack" else None
        primary = next(
            (e for e in beat.events if e.attack_roll or e.damage_roll or e.heal_roll
             or e.event_type == "defend"),
            None,
        )
        if primary is None or primary.actor_id is None or primary.target_id is None:
            return
        attacker, target = self._combatant(primary.actor_id), self._combatant(primary.target_id)
        name = self.data.actions[primary.action_id].name if primary.action_id else "Action"
        if warning is not None:
            self._say(warning.message, _AMBER)
            self._popup(target.id, "Opportunity attack!", _AMBER)
            name = f"Opportunity: {name}"
        self._face(self._figures[attacker.id], self._figures[target.id].actor.end)
        self._look_between(attacker.id, target.id)
        self.showcase.start(
            list(beat.events),
            actor_name=attacker.name,
            target_name=target.name,
            action_name=name,
            target_ac=primary.target_ac,
        )

    def _beat_done(self, beat: _Beat, dt: float) -> bool:
        if isinstance(beat, _Walk):
            actor = self._figures[beat.actor_id].actor
            actor.elapsed += dt
            self._walk_time += dt
            self._look_at_pixel(actor.pixel())
            return not actor.is_moving
        if isinstance(beat, _Strike):
            self.showcase.update(dt)
            if not beat.applied and (not self.showcase.is_active or self.showcase.is_impact_ready):
                beat.applied = True
                self._apply(
                    tuple(e for e in beat.events if e.event_type != "opportunity_attack")
                )
            return not self.showcase.is_active
        if isinstance(beat, _Pause):
            beat.seconds -= dt
            return beat.seconds <= 0.0
        return True

    def _next_beat_after(self, finished: _Beat) -> None:
        """Drop a finished beat; a walk goes straight into its next step, without a gap."""
        self._beat = None
        if not (isinstance(finished, _Walk) and self._queue):
            return
        following = self._queue[0]
        if isinstance(following, _Walk) and following.actor_id == finished.actor_id:
            actor = self._figures[finished.actor_id].actor
            self._beat = self._queue.popleft()
            actor.begin_step(following.start, following.end, actor.elapsed - actor.duration)

    def _apply(self, events: tuple[CombatEvent, ...]) -> None:
        """Make the consequences of events visible."""
        for event in events:
            color = _TEXT_PRIMARY
            message = event.message
            target = event.target_id
            figure = self._figures.get(target) if target else None
            if figure is not None and event.event_type in ("attack_hit", "attack_crit"):
                figure.hp = max(0, figure.hp - event.amount)
                crit = event.event_type == "attack_crit"
                color = _GOLD if crit else _RED
                figure.flash, figure.flash_color = _FLASH, color
                self._popup(target, f"-{event.amount}" + (" CRIT!" if crit else ""), color)
            elif figure is not None and event.event_type == "attack_miss":
                color = _TEXT_MUTED
                self._popup(target, "Miss", color)
            elif figure is not None and event.event_type == "heal":
                figure.hp = min(self._combatant(target).max_hp, figure.hp + event.amount)
                color = _GREEN
                self._popup(target, f"+{event.amount} HP", color)
            elif figure is not None and event.event_type == "revive":
                figure.hp = turns.REVIVE_HP
                color = _GREEN
                self._popup(target, "Back up!", color)
            elif figure is not None and event.event_type == "defend":
                color = _CYAN
                self._popup(target, f"+{event.amount} AC", color)
            elif figure is not None and event.event_type == "defeated":
                color = _RED
                figure.hp = 0
                if self._combatant(target).team == "enemy":
                    figure.present = False
                    self._popup(target, "Defeated!", color)
                else:  # A hero or ally can still be brought back.
                    message = f"{self._combatant(target).name} goes down!"
                    self._popup(target, "Down!", color)
            elif figure is not None and event.event_type == "enemy_surrender":
                figure.hp = 1
                color = _GOLD
                self._popup(target, "Surrenders!", color)
            elif event.event_type == "combat_end":
                color = _GOLD
            elif event.event_type in ("dash", "disengage") and target:
                color = _CYAN
                self._popup(target, f"{event.event_type.title()}!", color)
            self._say(message, color)

    def _settle(self) -> None:
        """Match the picture to the simulation once everything has been shown."""
        self._dirty = False
        for cid, figure in self._figures.items():
            combatant = self._combatant(cid)
            figure.hp = combatant.hp
            position = self.battle.positions.get(cid)
            figure.present = position is not None
            if position is not None and figure.actor.end != position:
                figure.actor.begin_step(position, position, STEP_DURATION)
                figure.actor.elapsed = figure.actor.duration

        if self.battle.combat.outcome is not CombatOutcome.ONGOING:
            self.selected = None
            self._reach = {}
            return

        actor = turns.active(self.battle)
        new_turn = actor.id != self.shown_id
        if self.battle.combat.round_number != self._round:
            self._round = self.battle.combat.round_number
            self._say(f"--- Round {self._round} ---", _GOLD)
            new_turn = True
        self.shown_id = actor.id
        player = actor.team == "party"
        self._reach = turns.reachable(self.battle) if player else {}
        if new_turn:
            self.selected = self._default_choice() if player else None
            self._lock = _INPUT_LOCK
            self._wait = 0.0
            self._look_at_pixel(self._figures[actor.id].actor.pixel())

    def _default_choice(self) -> str | None:
        """Start a turn with the first attack ready, so enemies can be clicked at once."""
        return next(
            (
                action_id
                for action_id in turns.active(self.battle).action_ids
                if self.data.actions[action_id].action_type is ActionType.ATTACK
            ),
            None,
        )

    def update(self, dt: float) -> None:
        dt = max(0.0, min(float(dt), _MAX_DT))
        self._clock += dt
        self._lock = max(0.0, self._lock - dt)
        for figure in self._figures.values():
            figure.flash = max(0.0, figure.flash - dt)
        for popup in self.popups:
            popup.update(dt)
        self.popups = [p for p in self.popups if not p.is_expired]

        if self._beat is None and self._queue:
            self._beat = self._queue.popleft()
            self._start_beat(self._beat)
        if self._beat is not None:
            if self._beat_done(self._beat, dt):
                self._next_beat_after(self._beat)
        elif self._dirty:
            self._settle()
        elif (
            self.battle.combat.outcome is CombatOutcome.ONGOING
            and is_computer_controlled(self.map_battle)
        ):
            self._wait += dt
            if self._wait >= _COMPUTER_DELAY:
                self._wait = 0.0
                self._queue_computer_turn()

        pan = pygame.Vector2()
        for key in self._held:
            pan += _PAN_KEYS[key]
        if pan:
            self._goal += pan * _PAN_SPEED * dt
        self._clamp_goal()
        self._focus += (self._goal - self._focus) * min(1.0, dt * 8.0)
        self._apply_camera()

    # -- camera -----------------------------------------------------------

    def _camera_bounds(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """Allowed camera offsets; vertically it overshoots the map to clear the panels."""
        camera = self.view.camera
        bounds = []
        for axis, before, after in ((0, 0, 0), (1, _TOP_HEIGHT, _BOTTOM_HEIGHT)):
            low = -before / WORLD_SCALE
            high = camera.world_size[axis] - camera.view_size[axis] + after / WORLD_SCALE
            if high < low:
                low = high = (low + high) / 2
            bounds.append((low, high))
        return bounds[0], bounds[1]

    def _anchor(self) -> pygame.Vector2:
        """The point of the view, between the panels, that the focus is shown at."""
        return pygame.Vector2(
            self.view.camera.view_size[0] / 2, (_TOP_HEIGHT + _PANEL_TOP) / 2 / WORLD_SCALE
        )

    def _clamp_goal(self) -> None:
        (low_x, high_x), (low_y, high_y) = self._camera_bounds()
        anchor = self._anchor()
        self._goal.x = max(low_x + anchor.x, min(self._goal.x, high_x + anchor.x))
        self._goal.y = max(low_y + anchor.y, min(self._goal.y, high_y + anchor.y))

    def _apply_camera(self) -> None:
        offset = self._focus - self._anchor()
        self.view.camera.offset = (round(offset.x), round(offset.y))

    def _look_at_pixel(self, pixel: tuple[float, float]) -> None:
        self._goal.update(pixel[0] + TILE_SIZE / 2, pixel[1] + TILE_SIZE / 2)
        self._clamp_goal()

    def _look_between(self, a: str, b: str) -> None:
        """Frame both creatures, or the target alone if they are far apart."""
        first, second = self._figures[a].actor.pixel(), self._figures[b].actor.pixel()
        if abs(first[0] - second[0]) > 500 or abs(first[1] - second[1]) > 180:
            first = second
        self._look_at_pixel(((first[0] + second[0]) / 2, (first[1] + second[1]) / 2))

    # -- small helpers ----------------------------------------------------

    def _combatant(self, cid: str) -> Combatant:
        return self.battle.combat.combatants[cid]

    def _say(self, message: str, color: Color) -> None:
        self.log.append((message, color))
        self._log_scroll = 0

    def _popup(self, cid: str, text: str, color: Color) -> None:
        x, y = self._screen(self._figures[cid].actor.pixel())
        # Stack popups that appear on the same creature at once.
        stacked = sum(1 for p in self.popups if abs(p.x - x - TILE_SIZE) < 8 and p.elapsed < 0.2)
        self.popups.append(FloatingPopup(text, color, x + TILE_SIZE, y - 30 - 28 * stacked))

    def _screen(self, world: tuple[int, int]) -> tuple[int, int]:
        view = self.view.camera.to_view(world)
        return view[0] * WORLD_SCALE, view[1] * WORLD_SCALE

    @staticmethod
    def _face(figure: _Figure, toward: Position) -> None:
        x, y = figure.actor.end
        figure.actor.face(toward[0] - x, toward[1] - y)

    def _face_nearest_foe(self, cid: str, figure: _Figure) -> None:
        actor = self._combatant(cid)
        foes = [
            position
            for other, position in self.battle.positions.items()
            if turns.is_hostile(actor, self._combatant(other))
        ]
        if foes:
            here = self.battle.positions[cid]
            self._face(figure, min(foes, key=lambda p: chebyshev(here, p)))

    # -- rendering: the map -----------------------------------------------

    def render(self, surface: pygame.Surface) -> None:
        self.view.draw_battle(surface, self._frames(), self._draw_tactics)
        self._draw_overheads(surface)
        for popup in self.popups:
            popup.render(surface, self._font_popup)
        self._draw_turn_order(surface)
        self._draw_bottom_panel(surface)
        if self.showcase.is_active:
            self._draw_showcase(surface)
        elif self._is_over:
            self._draw_outcome(surface)
        else:
            self._draw_tooltip(surface)

    def _frames(self) -> list[tuple[tuple[int, int], pygame.Surface]]:
        column = int(self._walk_time / (STEP_DURATION / 2)) % 4
        frames = []
        for figure in self._figures.values():
            if not figure.present:
                continue
            actor = figure.actor
            image = self.view.sprites.frame(
                actor.sprite_id, actor.facing, column if actor.is_moving else 0
            )
            if figure.hp <= 0:
                image = _downed(image)
            if figure.flash > 0.0:
                image = image.copy()
                image.fill(figure.flash_color, special_flags=pygame.BLEND_RGB_ADD)
            frames.append((actor.pixel(), image))
        return frames

    def _preview(self) -> tuple[Position, Move] | None:
        """The destination under the mouse and the way there, during the player's turn."""
        if not self.can_command or self.showcase.is_active:
            return None
        if not _TOP_HEIGHT <= self._hover[1] < _PANEL_TOP:
            return None
        tile, creature = self._under(self._hover)
        if creature is not None or tile not in self._reach:
            return None
        return tile, self._reach[tile]

    def _draw_tactics(self, world: pygame.Surface) -> None:
        camera = self.view.camera

        def rect_of(tile: Position) -> pygame.Rect:
            left, top = camera.to_view((tile[0] * TILE_SIZE, tile[1] * TILE_SIZE))
            return pygame.Rect(left, top, TILE_SIZE, TILE_SIZE)

        if self.can_command:
            wash = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
            wash.fill((70, 150, 255, 70))
            pygame.draw.rect(wash, (150, 205, 255, 150), wash.get_rect(), width=1)
            for tile in self._reach:
                world.blit(wash, rect_of(tile))

        for cid, figure in self._figures.items():
            if not figure.present:
                continue
            x, y = camera.to_view(figure.actor.pixel())
            ring = pygame.Rect(x + 2, y + 21, TILE_SIZE - 4, 12)
            pygame.draw.ellipse(world, _TEAM_COLORS[self._combatant(cid).team], ring, width=2)
            if cid == self.shown_id and self.battle.combat.outcome is CombatOutcome.ONGOING:
                grow = 2 if int(self._clock * 3) % 2 else 0
                pygame.draw.rect(
                    world, _GOLD, (x - grow, y - grow, TILE_SIZE + 2 * grow, TILE_SIZE + 2 * grow),
                    width=2, border_radius=6,
                )

        if self.can_command and self.selected is not None:
            for cid, position in self.battle.positions.items():
                if self._target_reason(cid) is None:
                    friendly = not turns.is_hostile(turns.active(self.battle), self._combatant(cid))
                    _draw_brackets(world, rect_of(position), _GREEN if friendly else _RED)

        preview = self._preview()
        if preview is not None:
            destination, route = preview
            tiles = [self.battle.positions[self.shown_id], *route.path]
            points = [rect_of(tile).center for tile in tiles]
            pygame.draw.lines(world, _GOLD, False, points, 2)
            for point in points[1:-1]:
                pygame.draw.circle(world, _GOLD, point, 3)
            pygame.draw.rect(world, _GOLD, rect_of(destination).inflate(-4, -4), width=2)
            for tile in turns.provoking_steps(self.battle, destination):
                pygame.draw.rect(world, _RED, rect_of(tile).inflate(-2, -2), width=2)

    def _draw_overheads(self, surface: pygame.Surface) -> None:
        """HP bars, names, and the preview labels, at window resolution."""
        _, hovered = self._under(self._hover)
        # The active creature goes last, so nothing covers its name.
        for cid, figure in sorted(self._figures.items(), key=lambda item: item[0] == self.shown_id):
            if not figure.present:
                continue
            combatant = self._combatant(cid)
            x, y = self._screen(figure.actor.pixel())
            center = x + TILE_SIZE
            if figure.hp <= 0:
                self._tag(surface, f"{combatant.name} (down)", (center, y + 8), _RED)
                continue
            bar = pygame.Rect(center - 24, y - 34, 48, 6)
            _draw_hp_bar(surface, bar, figure.hp, combatant.max_hp)
            if cid in (self.shown_id, hovered):
                color = _GOLD if cid == self.shown_id else _TEXT_PRIMARY
                self._tag(surface, combatant.name, (center, bar.y - 2), color)

        preview = self._preview()
        if preview is None:
            return
        destination, route = preview
        for tile in turns.provoking_steps(self.battle, destination):
            x, y = self._screen((tile[0] * TILE_SIZE, tile[1] * TILE_SIZE))
            badge = (x + 2 * TILE_SIZE - 10, y + 10)
            pygame.draw.circle(surface, _RED, badge, 11)
            mark = self._font_heading.render("!", True, _TEXT_PRIMARY)
            surface.blit(mark, mark.get_rect(center=(badge[0], badge[1] + 1)))

    def _tag(
        self, surface: pygame.Surface, text: str, midbottom: tuple[int, int], color: Color
    ) -> None:
        label = self._font_small.render(text, True, color)
        box = label.get_rect(midbottom=midbottom)
        pygame.draw.rect(surface, _PANEL_BG, box.inflate(10, 4), border_radius=5)
        surface.blit(label, box)

    # -- rendering: panels ------------------------------------------------

    def _draw_turn_order(self, surface: pygame.Surface) -> None:
        order = [cid for cid in self.battle.combat.turn_order if self._is_listed(cid)]
        if not order:
            return
        gap = 6
        width = min(128, (surface.get_width() - 180 - gap * (len(order) - 1)) // len(order))
        left = (surface.get_width() - (width * len(order) + gap * (len(order) - 1))) // 2
        left = max(left, 104)

        box = pygame.Rect(10, 8, 84, 34)
        pygame.draw.rect(surface, _PANEL_BG, box, border_radius=8)
        label = self._font_body.render(f"Round {self._round}", True, _GOLD)
        surface.blit(label, label.get_rect(center=box.center))

        for index, cid in enumerate(order):
            combatant, figure = self._combatant(cid), self._figures[cid]
            chip = pygame.Rect(left + index * (width + gap), 8, width, 76)
            current = cid == self.shown_id
            pygame.draw.rect(surface, _BUTTON_SELECTED if current else _PANEL_BG, chip,
                             border_radius=8)
            pygame.draw.rect(surface, _GOLD if current else _TEAM_COLORS[combatant.team], chip,
                             width=3 if current else 1, border_radius=8)
            name = _fit(combatant.name, self._font_tiny, width - 10)
            text = self._font_tiny.render(name, True, _TEXT_PRIMARY)
            surface.blit(text, text.get_rect(midtop=(chip.centerx, chip.y + 6)))
            image = self.view.sprites.frame(figure.actor.sprite_id, "down", 0)
            if figure.hp <= 0:
                image = _downed(image)
            surface.blit(image, (chip.centerx - FRAME_WIDTH // 2, chip.y + 14))
            bar = pygame.Rect(chip.x + 6, chip.bottom - 14, width - 12, 10)
            _draw_hp_bar(surface, bar, figure.hp, combatant.max_hp)
            value = f"{figure.hp}/{combatant.max_hp}"
            _draw_shadowed(surface, self._font_tiny, value, bar.center)

    def _is_listed(self, cid: str) -> bool:
        return cid in self._figures and self._figures[cid].present

    def _draw_bottom_panel(self, surface: pygame.Surface) -> None:
        panel = pygame.Rect(8, _PANEL_TOP, surface.get_width() - 16, _BOTTOM_HEIGHT - 8)
        pygame.draw.rect(surface, _PANEL_BG, panel, border_radius=10)
        pygame.draw.rect(surface, _PANEL_BORDER, panel, width=2, border_radius=10)
        self._draw_log(surface, pygame.Rect(842, panel.y + 6, panel.right - 850, panel.height - 12))

        self.button_rects = {}
        self.end_turn_rect = pygame.Rect(0, 0, 0, 0)
        if self.battle.combat.outcome is not CombatOutcome.ONGOING and not self.is_busy:
            return
        actor = self._combatant(self.shown_id)
        if actor.team != "party":
            text = self._font_heading.render(
                f"{actor.name} is acting...", True, _TEAM_COLORS[actor.team]
            )
            surface.blit(text, (24, panel.y + 14))
            return

        title = self._font_heading.render(f"{actor.name}'s turn", True, _GOLD)
        surface.blit(title, (24, panel.y + 10))
        self._draw_budget(surface, max(230, 24 + title.get_width() + 24), panel.y + 12)

        gap = 6
        choices = self.choices
        width = min(112, (700 - gap * (len(choices) - 1)) // len(choices))
        for index, key in enumerate(choices):
            rect = pygame.Rect(20 + index * (width + gap), panel.y + 40, width, 90)
            self.button_rects[key] = rect
            self._draw_button(surface, rect, index, key)

        self.end_turn_rect = pygame.Rect(732, panel.y + 40, 98, 90)
        hovered = self.can_command and self.end_turn_rect.collidepoint(self._hover)
        pygame.draw.rect(surface, _BUTTON_HOVER if hovered else _BUTTON_BG, self.end_turn_rect,
                         border_radius=8)
        pygame.draw.rect(surface, _GOLD, self.end_turn_rect, width=2, border_radius=8)
        for offset, (text, color) in enumerate(
            (("End turn", _TEXT_PRIMARY), ("[Space]", _TEXT_MUTED))
        ):
            label = self._font_body.render(text, True, color)
            surface.blit(label, label.get_rect(
                center=(self.end_turn_rect.centerx, self.end_turn_rect.y + 34 + offset * 22)
            ))

        hint = self._font_tiny.render(
            "Click a blue tile to move  |  1-9 pick  |  click a marked target  |  "
            "Right-click / Esc cancel  |  WASD look around",
            True, _TEXT_MUTED,
        )
        surface.blit(hint, (24, panel.y + 140))

    def _draw_budget(self, surface: pygame.Surface, left: int, top: int) -> None:
        turn = self.battle.turn
        label = self._font_body.render(f"Movement {turn.movement_left}", True, _TEXT_PRIMARY)
        surface.blit(label, (left, top + 2))
        left += label.get_width() + 8
        for index in range(max(turns.BASE_MOVEMENT, turn.movement_left)):
            pip = pygame.Rect(left + index * 11, top + 4, 8, 12)
            filled = index < turn.movement_left
            pygame.draw.rect(surface, _CYAN if filled else _BUTTON_OFF, pip, border_radius=2)
        left += max(turns.BASE_MOVEMENT, turn.movement_left) * 11 + 24
        for name, used, color in (
            ("Action", turn.action_used, _GREEN),
            ("Bonus action", turn.bonus_used, _AMBER),
        ):
            pygame.draw.circle(surface, _BUTTON_OFF if used else color, (left + 7, top + 10), 7)
            pygame.draw.circle(surface, color, (left + 7, top + 10), 7, width=1)
            label = self._font_body.render(name, True, _TEXT_OFF if used else _TEXT_PRIMARY)
            surface.blit(label, (left + 20, top + 2))
            left += label.get_width() + 44

    def _describe(self, key: str) -> tuple[str, str, str]:
        """Label, cost, and reach of an action bar entry."""
        if key in _EXTRA_LABELS:
            cost = "Bonus" if key == _REVIVE else "Action"
            reach = {_DASH: f"+{turns.BASE_MOVEMENT} move", _DISENGAGE: "Safe retreat",
                     _REVIVE: "Adjacent ally"}[key]
            return _EXTRA_LABELS[key], cost, reach
        action = self.data.actions[key]
        cost = "Bonus" if action.cost is ActionCost.BONUS else "Action"
        if action.target_side is TargetSide.SELF:
            reach = "Self"
        elif action.range <= 1:
            reach = "Melee" if action.action_type is ActionType.ATTACK else "Touch"
        else:
            reach = f"Range {action.range}"
        return action.name, cost, reach

    def _draw_button(
        self, surface: pygame.Surface, rect: pygame.Rect, index: int, key: str
    ) -> None:
        name, cost, reach = self._describe(key)
        available = self.can_command and self._blocked_reason(key) is None
        selected = key == self.selected
        hovered = available and rect.collidepoint(self._hover)
        fill = _BUTTON_SELECTED if selected else _BUTTON_HOVER if hovered else _BUTTON_BG
        pygame.draw.rect(surface, fill if available else _BUTTON_OFF, rect, border_radius=8)
        pygame.draw.rect(surface, _GOLD if selected else _PANEL_BORDER, rect,
                         width=3 if selected else 1, border_radius=8)
        number = self._font_body.render(str(index + 1), True, _GOLD if available else _TEXT_OFF)
        surface.blit(number, (rect.x + 8, rect.y + 6))
        kind = self._font_tiny.render(
            cost, True, (_AMBER if cost == "Bonus" else _GREEN) if available else _TEXT_OFF
        )
        surface.blit(kind, (rect.right - kind.get_width() - 7, rect.y + 7))
        color = _TEXT_PRIMARY if available else _TEXT_OFF
        for line, text in enumerate(_wrap(name, self._font_body, rect.width - 10)[:2]):
            label = self._font_body.render(text, True, color)
            surface.blit(label, label.get_rect(midtop=(rect.centerx, rect.y + 28 + line * 18)))
        label = self._font_tiny.render(reach, True, _TEXT_MUTED if available else _TEXT_OFF)
        surface.blit(label, label.get_rect(midbottom=(rect.centerx, rect.bottom - 8)))

    def _draw_log(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        pygame.draw.rect(surface, _BUTTON_OFF, rect, border_radius=8)
        line_height = 17
        for message, color in self.log[self._logged:]:
            self._log_lines += [
                (text, color) for text in _wrap(message, self._font_small, rect.width - 16)
            ]
        self._logged = len(self.log)
        lines = self._log_lines
        visible = (rect.height - 10) // line_height
        self._log_scroll = min(self._log_scroll, max(0, len(lines) - visible))
        end = len(lines) - self._log_scroll
        for row, (text, color) in enumerate(lines[max(0, end - visible):end]):
            label = self._font_small.render(text, True, color)
            surface.blit(label, (rect.x + 8, rect.y + 7 + row * line_height))

    def _draw_tooltip(self, surface: pygame.Surface) -> None:
        if not _TOP_HEIGHT <= self._hover[1] < _PANEL_TOP:
            return
        lines: list[tuple[str, Color]] = []
        _, creature = self._under(self._hover)
        preview = self._preview()
        if creature is not None:
            combatant = self._combatant(creature)
            hp = self._figures[creature].hp
            lines.append((
                f"{combatant.name}  HP {hp}/{combatant.max_hp}  AC {combatant.effective_ac}",
                _TEXT_PRIMARY,
            ))
            if self.can_command and self.selected is not None:
                reason = self._target_reason(creature)
                name = self._describe(self.selected)[0]
                lines.append(
                    (f"Click: {name}", _GREEN) if reason is None else (reason, _AMBER)
                )
        elif preview is not None:
            destination, route = preview
            lines.append(
                (f"Move {route.cost} of {self.battle.turn.movement_left}", _TEXT_PRIMARY)
            )
            if turns.provoking_steps(self.battle, destination):
                lines.append(("Provokes an opportunity attack!", _RED))
        if not lines:
            return
        labels = [self._font_body.render(text, True, color) for text, color in lines]
        box = pygame.Rect(0, 0, max(l.get_width() for l in labels) + 16, len(labels) * 20 + 10)
        box.topleft = (self._hover[0] + 18, self._hover[1] + 18)
        box.right = min(box.right, surface.get_width() - 4)
        box.bottom = min(box.bottom, _PANEL_TOP - 4)
        pygame.draw.rect(surface, _PANEL_BG, box, border_radius=6)
        pygame.draw.rect(surface, _PANEL_BORDER, box, width=1, border_radius=6)
        for row, label in enumerate(labels):
            surface.blit(label, (box.x + 8, box.y + 6 + row * 20))

    def _draw_showcase(self, surface: pygame.Surface) -> None:
        """Put the die on the half of the screen away from its target."""
        entry = self.showcase.entry
        assert entry is not None
        left = surface.get_width() - 420
        if entry.target_id in self._figures:
            target_x = self._screen(self._figures[entry.target_id].actor.pixel())[0]
            if target_x > surface.get_width() / 2:
                left = 20
        self.showcase.render(surface, pygame.Rect(left, 140, 400, 340), self._hover)

    def _draw_outcome(self, surface: pygame.Surface) -> None:
        victory = self.battle.combat.outcome is CombatOutcome.VICTORY
        if not victory:
            title, detail = "Defeat", "All four heroes are down."
        elif self.battle.combat.surrendered_enemy_id is not None:
            name = self._combatant(self.battle.combat.surrendered_enemy_id).name
            title, detail = "Victory", f"{name} surrenders."
        else:
            title, detail = "Victory", "No enemy is left standing."
        box = pygame.Rect(0, 0, 420, 200)
        box.center = (surface.get_width() // 2, (_TOP_HEIGHT + _PANEL_TOP) // 2)
        pygame.draw.rect(surface, _PANEL_BG, box, border_radius=14)
        pygame.draw.rect(surface, _GOLD if victory else _RED, box, width=3, border_radius=14)
        label = self._font_title.render(title, True, _GOLD if victory else _RED)
        surface.blit(label, label.get_rect(center=(box.centerx, box.y + 48)))
        label = self._font_body.render(detail, True, _TEXT_PRIMARY)
        surface.blit(label, label.get_rect(center=(box.centerx, box.y + 92)))
        self.continue_rect = pygame.Rect(box.centerx - 110, box.bottom - 62, 220, 42)
        hovered = self.continue_rect.collidepoint(self._hover)
        pygame.draw.rect(surface, _BUTTON_HOVER if hovered else _BUTTON_BG, self.continue_rect,
                         border_radius=8)
        pygame.draw.rect(surface, _GOLD, self.continue_rect, width=2, border_radius=8)
        label = self._font_body.render("Continue  [Space]", True, _TEXT_PRIMARY)
        surface.blit(label, label.get_rect(center=self.continue_rect.center))


# -- drawing helpers ----------------------------------------------------------


def _downed(frame: pygame.Surface) -> pygame.Surface:
    """A standing frame laid on its side and darkened."""
    lying = pygame.Surface((FRAME_WIDTH, FRAME_HEIGHT), pygame.SRCALPHA)
    lying.blit(pygame.transform.rotate(frame, 90), (-8, FRAME_HEIGHT - FRAME_WIDTH))
    lying.fill((205, 150, 160), special_flags=pygame.BLEND_RGB_MULT)
    return lying


def _draw_brackets(surface: pygame.Surface, rect: pygame.Rect, color: Color) -> None:
    arm = 9
    for x, step_x in ((rect.left, 1), (rect.right - 1, -1)):
        for y, step_y in ((rect.top, 1), (rect.bottom - 1, -1)):
            pygame.draw.line(surface, color, (x, y), (x + step_x * arm, y), 3)
            pygame.draw.line(surface, color, (x, y), (x, y + step_y * arm), 3)


def _draw_hp_bar(surface: pygame.Surface, rect: pygame.Rect, hp: int, max_hp: int) -> None:
    ratio = max(0.0, min(1.0, hp / max_hp)) if max_hp else 0.0
    pygame.draw.rect(surface, (12, 12, 18), rect)
    color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
    surface.fill(color, (rect.x, rect.y, round(rect.width * ratio), rect.height))


def _draw_shadowed(
    surface: pygame.Surface, font: pygame.font.Font, text: str, center: tuple[int, int]
) -> None:
    for color, offset in (((12, 12, 18), 1), (_TEXT_PRIMARY, 0)):
        label = font.render(text, True, color)
        surface.blit(label, label.get_rect(center=(center[0] + offset, center[1] + offset)))


def _fit(text: str, font: pygame.font.Font, max_width: int) -> str:
    while text and font.size(text)[0] > max_width:
        text = text[:-1]
    return text


def _wrap(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and font.size(candidate)[0] <= max_width:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines
