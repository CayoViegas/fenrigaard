"""Walkable pygame-ce map view backed by `core.exploration.ExplorationState`.

The world is drawn on a small surface at 32x32 tiles and scaled 2x; portraits and
names are drawn on top at window resolution. What the map asks for (messages,
events, services, exits) is handed to the owner, one request at a time.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import sqrt

import pygame

from fenrigaard.core.exploration import (
    ExitRequest,
    ExplorationState,
    InteractionRequest,
    NpcMove,
    StepRequest,
    StepResult,
)
from fenrigaard.core.grid import Cover, Position, Tile
from fenrigaard.core.maps import MapData
from fenrigaard.core.party import CampaignState
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.camera import Camera
from fenrigaard.ui.character_sprites import FRAME_HEIGHT, FRAME_WIDTH, CharacterSprites

Color = tuple[int, int, int]

TILE_SIZE = 32
WORLD_SCALE = 2
STEP_DURATION = 0.17
# Out of combat a diagonal covers more ground, so it takes proportionally longer.
DIAGONAL_STEP_DURATION = STEP_DURATION * sqrt(2)
# Wait before the first step from standstill, so two keys pressed together read as a diagonal.
_KEY_GRACE = 0.04
_MAX_DT = 0.1
_PORTRAIT_SIZE = 72
_WALL_RISE = 16
_CLIFF_HEIGHT_PER_LEVEL = 7

_MOVE_KEYS: dict[int, Position] = {
    pygame.K_UP: (0, -1), pygame.K_w: (0, -1),
    pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1),
    pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0),
    pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0),
}
_INTERACT_KEYS = (pygame.K_e, pygame.K_SPACE)

_VOID: Color = (12, 12, 18)
# Ground color per height level: higher ground is clearly lighter.
_FLOOR_BY_LEVEL: tuple[Color, ...] = ((66, 92, 62), (112, 138, 82), (164, 176, 112))
_CLIFF: Color = (96, 70, 52)
_CLIFF_DARK: Color = (58, 40, 32)
_RIM: Color = (228, 230, 176)
_MUD: Color = (104, 72, 44)
_MUD_DARK: Color = (72, 48, 30)
_MUD_SHINE: Color = (146, 112, 74)
_STAIR_LIGHT: Color = (188, 176, 156)
_STAIR_DARK: Color = (92, 84, 76)
_WALL_TOP: Color = (142, 146, 162)
_WALL_FRONT: Color = (78, 80, 98)
_WALL_LINE: Color = (46, 46, 60)
_PLANK: Color = (138, 100, 66)
_PLANK_LINE: Color = (98, 68, 44)
_TIMBER_TOP: Color = (112, 76, 48)
_TIMBER: Color = (82, 54, 36)
_TIMBER_LINE: Color = (46, 30, 20)
_PLASTER: Color = (186, 162, 122)
_ROCK_TOP: Color = (124, 116, 104)
_ROCK: Color = (84, 76, 68)
_ROCK_LINE: Color = (52, 46, 42)
_TRUNK: Color = (96, 64, 38)
_LEAF_DARK: Color = (30, 66, 36)
_LEAF: Color = (46, 96, 48)
_LEAF_LIGHT: Color = (78, 132, 62)
_TABLE_TOP: Color = (176, 124, 70)
_TABLE_EDGE: Color = (108, 72, 42)

_PANEL_BG: Color = (31, 36, 49)
_PANEL_BORDER: Color = (58, 67, 89)
_TEXT_PRIMARY: Color = (238, 242, 249)
_TEXT_MUTED: Color = (154, 166, 188)
_GOLD: Color = (234, 186, 74)
_GREEN: Color = (68, 194, 102)
_AMBER: Color = (224, 162, 54)
_RED: Color = (224, 86, 86)


@dataclass
class Actor:
    """Presentation state of one character: where it is drawn, not where it logically is."""

    sprite_id: str
    start: Position
    end: Position
    facing: str = "down"
    elapsed: float = STEP_DURATION
    duration: float = STEP_DURATION

    @property
    def is_moving(self) -> bool:
        return self.elapsed < self.duration

    def begin_step(self, start: Position, end: Position, elapsed: float) -> None:
        self.start, self.end, self.elapsed = start, end, elapsed
        diagonal = start[0] != end[0] and start[1] != end[1]
        self.duration = DIAGONAL_STEP_DURATION if diagonal else STEP_DURATION
        self.face(end[0] - start[0], end[1] - start[1])

    def face(self, dx: int, dy: int) -> None:
        """Turn toward a direction. Sheets have 4 facings, so diagonals face sideways."""
        if dx:
            self.facing = "right" if dx > 0 else "left"
        elif dy:
            self.facing = "down" if dy > 0 else "up"

    def pixel(self) -> tuple[int, int]:
        """Top-left of the drawn tile position, in world pixels."""
        t = min(1.0, self.elapsed / self.duration)
        return (
            round((self.start[0] + (self.end[0] - self.start[0]) * t) * TILE_SIZE),
            round((self.start[1] + (self.end[1] - self.start[1]) * t) * TILE_SIZE),
        )


class ExplorationScene:
    """Walk the party leader around one map."""

    def __init__(
        self,
        state: ExplorationState,
        map_data: MapData,
        campaign: CampaignState,
        assets: AssetProvider,
        sprites: CharacterSprites,
        *,
        on_request: Callable[[InteractionRequest | ExitRequest], None],
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        self.state = state
        self.map_name = map_data.name
        self.campaign = campaign
        self.assets = assets
        self.sprites = sprites
        self.on_request = on_request
        self.screen_size = screen_size

        spawn = state.leader_position
        self._leader = Actor(campaign.player.sprite_id, spawn, spawn)
        self._npc_names = {npc.id: npc.name for npc in map_data.npcs}
        positions = state.npc_positions
        self._npcs = {
            npc.id: Actor(npc.sprite_id, positions[npc.id], positions[npc.id])
            for npc in map_data.npcs
            if npc.id in positions
        }
        self._triggers = map_data.triggers

        self._held: list[int] = []
        self._grace = 0.0
        self._route: list[Position] = []
        self._target_npc: str | None = None
        self._pending: list[InteractionRequest | StepRequest] = []
        self._approach: list[NpcMove] = []
        self._walk_time = 0.0
        self.portrait_rects: list[pygame.Rect] = []

        grid = state.grid
        self._world_size = (grid.width * TILE_SIZE, grid.height * TILE_SIZE)
        view = (screen_size[0] // WORLD_SCALE, screen_size[1] // WORLD_SCALE)
        self.camera = Camera(view, self._world_size)
        self._world = pygame.Surface(view)
        self._ground = self._build_ground()
        self._decals = self._build_decals()
        self._props = self._build_props()
        self._follow_leader()

        if not pygame.font.get_init():
            pygame.font.init()
        self._font_body = pygame.font.Font(None, 28)
        self._font_name = pygame.font.Font(None, 22)
        self._font_small = pygame.font.Font(None, 18)

        # World layers, bottom to top.
        self.layers: tuple[Callable[[], None], ...] = (
            self._draw_ground,
            self._draw_ground_decals,
            self._draw_tactical_ui,
            self._draw_entities_and_props,
            self._draw_vfx,
            self._draw_lighting_and_fog,
        )

    # -- public queries ---------------------------------------------------

    @property
    def route(self) -> tuple[Position, ...]:
        return tuple(self._route)

    @property
    def npc_ids(self) -> tuple[str, ...]:
        """The NPCs currently drawn."""
        return tuple(self._npcs)

    def tile_screen_position(self, tile: Position) -> tuple[int, int]:
        """Window coordinates of the center of a tile."""
        half = TILE_SIZE // 2
        view = self.camera.to_view((tile[0] * TILE_SIZE + half, tile[1] * TILE_SIZE + half))
        return view[0] * WORLD_SCALE, view[1] * WORLD_SCALE

    # -- control ----------------------------------------------------------

    def stop(self) -> None:
        """Drop all pending movement; a held key has to be pressed again."""
        self._cancel_route()
        self._held.clear()
        self._grace = 0.0

    def hide_npcs(self, npc_ids: Iterable[str]) -> None:
        """Stop drawing NPCs that are about to leave the map."""
        for npc_id in npc_ids:
            self._npcs.pop(npc_id, None)

    def resync(self) -> None:
        """Catch up after the state changed outside the map, such as a resolved event."""
        self.stop()
        self._pending.clear()
        self._approach.clear()
        positions = self.state.npc_positions
        self._npcs = {key: actor for key, actor in self._npcs.items() if key in positions}
        for actor, tile in [
            (self._leader, self.state.leader_position),
            *((actor, positions[key]) for key, actor in self._npcs.items()),
        ]:
            if actor.end != tile:
                actor.begin_step(tile, tile, STEP_DURATION)
                actor.elapsed = actor.duration
        self._follow_leader()

    # -- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            self._on_key_down(event.key)
        elif event.type == pygame.KEYUP:
            self._on_key_up(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._on_click(event.pos)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self._held.clear()

    def _on_key_down(self, key: int) -> None:
        self._cancel_route()
        if key in _INTERACT_KEYS:
            self._interact()
        elif key in _MOVE_KEYS:
            if not self._held and not self._leader.is_moving:
                self._grace = _KEY_GRACE
            self._held.append(key)

    def _on_key_up(self, key: int) -> None:
        if key not in self._held:
            return
        # A tap shorter than the grace period still takes its step.
        if self._grace > 0.0 and not self._leader.is_moving:
            self._grace = 0.0
            self._start_next_step(0.0)
        if key in self._held:
            self._held.remove(key)

    def _on_click(self, position: tuple[int, int]) -> None:
        if self._pending or any(rect.collidepoint(position) for rect in self.portrait_rects):
            return
        world = self.camera.to_world((position[0] // WORLD_SCALE, position[1] // WORLD_SCALE))
        tile = (world[0] // TILE_SIZE, world[1] // TILE_SIZE)
        self._cancel_route()
        npc_id = self._npc_at(world, tile)
        if npc_id is not None:
            if self.state.interact(npc_id) is not None:
                self._interact(npc_id)
            else:
                self._target_npc = npc_id
                self._route = self.state.path_next_to(npc_id)
                if not self._route:
                    self._target_npc = None
        elif self.state.grid.in_bounds(tile):
            self._route = self.state.path_to(tile)

    def _npc_at(self, world: tuple[int, int], tile: Position) -> str | None:
        """The NPC whose drawn sprite, or else tile, is under a world position."""
        for npc_id, actor in self._npcs.items():
            if self._sprite_rect(actor).collidepoint(world):
                return npc_id
        for npc_id, position in self.state.npc_positions.items():
            if position == tile:
                return npc_id
        return None

    # -- simulation glue --------------------------------------------------

    def update(self, dt: float) -> None:
        dt = max(0.0, min(float(dt), _MAX_DT))
        if self._pending and not self._leader.is_moving:
            if self._advance_approach(dt):
                return
            self.on_request(self._pending.pop(0))
            return
        was_moving = self._leader.is_moving
        for actor in (self._leader, *self._npcs.values()):
            if actor.is_moving:
                actor.elapsed += dt

        if self._grace > 0.0:
            self._grace = max(0.0, self._grace - dt)
        if not self._leader.is_moving and self._grace == 0.0:
            # Carry the overshoot into the next step so held movement never pauses.
            leftover = self._leader.elapsed - self._leader.duration if was_moving else 0.0
            self._start_next_step(min(leftover, _MAX_DT))

        self._walk_time = self._walk_time + dt if self._leader.is_moving else 0.0
        self._follow_leader()

    def _advance_approach(self, dt: float) -> bool:
        """Animate a foe walking up to the leader; True while it is still on its way."""
        walking = [actor for actor in self._npcs.values() if actor.is_moving]
        for actor in walking:
            actor.elapsed += dt
        self._walk_time += dt
        if any(actor.is_moving for actor in self._npcs.values()):
            return True
        if not self._approach:
            return False
        move = self._approach.pop(0)
        actor = self._npcs[move.npc_id]
        actor.begin_step(move.start, move.end, 0.0)
        if not self._approach:
            x, y = self.state.leader_position
            self._leader.face(move.end[0] - x, move.end[1] - y)
        return True

    def _start_next_step(self, elapsed: float) -> None:
        """Begin the next step from the held keys or the click route, if there is one."""
        if self._pending:
            return
        target = self._held_target()
        if target is not None:
            self._cancel_route()
            result = self.state.try_step(target)
            if result.moved:
                self._apply_step(result, elapsed)
            else:
                x, y = self.state.leader_position
                self._leader.face(target[0] - x, target[1] - y)
        elif self._target_npc is not None:
            self._chase_npc(elapsed)
        elif self._route:
            self._follow_route(elapsed)

    def _held_target(self) -> Position | None:
        directions = {_MOVE_KEYS[key] for key in self._held}
        dx = sum(direction[0] for direction in directions)
        dy = sum(direction[1] for direction in directions)
        if not dx and not dy:
            return None
        x, y = self.state.leader_position
        return x + dx, y + dy

    def _follow_route(self, elapsed: float) -> None:
        goal = self._route[-1]
        result = self.state.try_step(self._route[0])
        if not result.moved:
            # Someone walked into the way: plan again, or give up.
            self._route = self.state.path_to(goal)
            if not self._route:
                return
            result = self.state.try_step(self._route[0])
        if not result.moved:
            self._route = []
            return
        self._route.pop(0)
        self._apply_step(result, elapsed)

    def _chase_npc(self, elapsed: float) -> None:
        """Walk toward a clicked NPC, which may be patrolling, and talk on arrival."""
        assert self._target_npc is not None
        if self.state.interact(self._target_npc) is not None:
            self._interact(self._target_npc)
            self._cancel_route()
            return
        self._route = self.state.path_next_to(self._target_npc)
        result = self.state.try_step(self._route[0]) if self._route else StepResult(moved=False)
        if not result.moved:
            self._cancel_route()
            return
        self._route.pop(0)
        self._apply_step(result, elapsed)

    def _apply_step(self, result: StepResult, elapsed: float) -> None:
        self._leader.begin_step(self._leader.end, self.state.leader_position, elapsed)
        for move in result.npc_moves:
            self._npcs[move.npc_id].begin_step(move.start, move.end, elapsed)
        self._approach.extend(result.approach)
        if result.requests:
            self._pending.extend(result.requests)
            self.stop()

    def _interact(self, npc_id: str | None = None) -> None:
        request = self.state.interact(npc_id)
        if request is None or self._pending:
            return
        self.stop()
        x, y = self.state.leader_position
        npc_x, npc_y = self.state.npc_positions[request.source_id]
        self._leader.face(npc_x - x, npc_y - y)
        self._npcs[request.source_id].face(x - npc_x, y - npc_y)
        self._pending.append(request)

    def _cancel_route(self) -> None:
        self._route = []
        self._target_npc = None

    def _follow_leader(self) -> None:
        x, y = self._leader.pixel()
        self.camera.follow((x + TILE_SIZE / 2, y + TILE_SIZE / 2))

    # -- static map art ---------------------------------------------------

    def _level(self, x: int, y: int) -> int:
        return self.state.grid.tile((x, y)).elevation

    def _floor_color(self, level: int) -> Color:
        return _FLOOR_BY_LEVEL[min(level, len(_FLOOR_BY_LEVEL) - 1)]

    def _build_ground(self) -> pygame.Surface:
        grid = self.state.grid
        ground = pygame.Surface(self._world_size)
        indoor = any(
            grid.tile((x, y)).terrain == "wood_floor"
            for x in range(grid.width)
            for y in range(grid.height)
        )
        for y in range(grid.height):
            for x in range(grid.width):
                tile = grid.tile((x, y))
                rect = pygame.Rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE)
                if tile.is_stairs:
                    self._draw_stairs(ground, rect, x, y)
                elif tile.movement_cost > 1:
                    _draw_mud(ground, rect, x, y)
                elif indoor:
                    _draw_planks(ground, rect, x, y)
                else:
                    color = self._floor_color(tile.elevation)
                    if (x + y) % 2:
                        color = (color[0] - 5, color[1] - 5, color[2] - 5)
                    ground.fill(color, rect)
                    for i in range(3):
                        spot = (x * 37 + y * 17 + i * 11) % 28, (x * 13 + y * 29 + i * 19) % 28
                        ground.fill(
                            (color[0] - 14, color[1] - 14, color[2] - 14),
                            (rect.x + spot[0] + 1, rect.y + spot[1] + 1, 2, 2),
                        )
        return ground

    def _draw_stairs(self, surface: pygame.Surface, rect: pygame.Rect, x: int, y: int) -> None:
        """Draw treads across the direction of the climb, getting lighter toward the top."""
        grid = self.state.grid
        level = self._level(x, y)
        west = self._level(x - 1, y) if x > 0 else level
        east = self._level(x + 1, y) if x < grid.width - 1 else level
        north = self._level(x, y - 1) if y > 0 else level
        south = self._level(x, y + 1) if y < grid.height - 1 else level
        sideways = abs(east - west) >= abs(south - north)
        rising = east >= west if sideways else south >= north
        surface.fill(_STAIR_DARK, rect)
        for i in range(4):
            step = i if rising else 3 - i
            shade = 108 + step * 28
            tread = (
                pygame.Rect(rect.x + i * 8, rect.y, 7, TILE_SIZE)
                if sideways
                else pygame.Rect(rect.x, rect.y + i * 8, TILE_SIZE, 7)
            )
            surface.fill((shade, shade - 8, shade - 24), tread)
            surface.fill(_STAIR_LIGHT, (tread.x, tread.y, 2 if sideways else TILE_SIZE,
                                        TILE_SIZE if sideways else 2))

    def _build_decals(self) -> pygame.Surface:
        """Ledges, cliff faces, and shadows wherever the height changes."""
        grid = self.state.grid
        decals = pygame.Surface(self._world_size, pygame.SRCALPHA)
        for y in range(grid.height):
            for x in range(grid.width):
                tile = grid.tile((x, y))
                if not tile.is_walkable:
                    continue
                left, top = x * TILE_SIZE, y * TILE_SIZE
                for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
                    other = (x + dx, y + dy)
                    if not grid.in_bounds(other) or not grid.tile(other).is_walkable:
                        continue
                    drop = tile.elevation - grid.tile(other).elevation
                    # Stairs join their two levels, so no ledge is drawn on them.
                    if drop == 0 or tile.is_stairs or grid.tile(other).is_stairs:
                        continue
                    if drop > 0:
                        _draw_rim(decals, left, top, dx, dy)
                    elif dy == -1:
                        _draw_cliff(decals, left, top, -drop)
                    else:
                        _draw_side_shadow(decals, left, top, dx, dy)
        return decals

    def _build_props(self) -> list[tuple[int, int, int, pygame.Surface]]:
        """Everything standing on a blocked tile, as `(base_y, x, top, surface)`."""
        grid = self.state.grid
        surfaces: dict[str, pygame.Surface] = {}
        props = []
        for y in range(grid.height):
            for x in range(grid.width):
                tile = grid.tile((x, y))
                if tile.is_walkable:
                    continue
                if tile.terrain not in surfaces:
                    surfaces[tile.terrain] = _prop_surface(tile)
                surface = surfaces[tile.terrain]
                base = (y + 1) * TILE_SIZE
                props.append((base, x * TILE_SIZE, base - surface.get_height(), surface))
        return props

    # -- rendering --------------------------------------------------------

    def render(self, surface: pygame.Surface, *, show_party: bool = True) -> None:
        """Draw the map; `show_party` hides the portraits while something else shows HP."""
        self._world.fill(_VOID)
        for draw_layer in self.layers:
            draw_layer()
        self._blit_world(surface)
        self._draw_names(surface)
        if show_party:
            self._draw_portraits(surface)
        else:
            self.portrait_rects = []
        self._draw_header(surface)

    def draw_battle(
        self,
        surface: pygame.Surface,
        figures: Iterable[tuple[tuple[int, int], pygame.Surface]],
        tactical: Callable[[pygame.Surface], None],
    ) -> None:
        """Draw this map with a fight on it instead of the leader and NPCs.

        `figures` are `(world pixel top-left of the tile, 32x48 frame)` pairs and `tactical`
        draws on the world surface, under the characters. The caller moves `camera`.
        """
        self._world.fill(_VOID)
        self._draw_ground()
        self._world.blit(self._decals, self.camera.to_view((0, 0)))
        tactical(self._world)
        self._draw_sorted(
            (y + TILE_SIZE, x, y + TILE_SIZE - FRAME_HEIGHT, frame)
            for (x, y), frame in figures
        )
        self._blit_world(surface)

    def _blit_world(self, surface: pygame.Surface) -> None:
        scaled = (self._world.get_width() * WORLD_SCALE, self._world.get_height() * WORLD_SCALE)
        surface.blit(pygame.transform.scale(self._world, scaled), (0, 0))

    def _draw_ground(self) -> None:
        self._world.blit(self._ground, self.camera.to_view((0, 0)))

    def _draw_ground_decals(self) -> None:
        self._world.blit(self._decals, self.camera.to_view((0, 0)))
        for trigger in self._triggers:
            resolved = trigger.event is not None and (
                trigger.event.event_id in self.state.resolved_events
            )
            if resolved or trigger.id in self.state.fired_triggers:
                continue
            x, y = self.camera.to_view(
                (trigger.position[0] * TILE_SIZE + 16, trigger.position[1] * TILE_SIZE + 16)
            )
            pygame.draw.polygon(
                self._world, _GOLD, [(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], width=1
            )

    def _draw_tactical_ui(self) -> None:
        for index, (x, y) in enumerate(self._route):
            left, top = self.camera.to_view((x * TILE_SIZE, y * TILE_SIZE))
            if index == len(self._route) - 1:
                pygame.draw.rect(self._world, _GOLD, (left + 3, top + 3, 26, 26), width=2)
            else:
                pygame.draw.circle(self._world, _GOLD, (left + 16, top + 16), 3)

    def _draw_entities_and_props(self) -> None:
        drawables = []
        column = int(self._walk_time / (STEP_DURATION / 2))
        for actor in (self._leader, *self._npcs.values()):
            rect = self._sprite_rect(actor)
            frame = self.sprites.frame(
                actor.sprite_id, actor.facing, column % 4 if actor.is_moving else 0
            )
            drawables.append((rect.bottom, rect.x, rect.y, frame))
        self._draw_sorted(drawables)

    def _draw_sorted(self, characters: Iterable[tuple[int, int, int, pygame.Surface]]) -> None:
        view = self._world.get_rect()
        # Y-sorted by base, so whatever stands further south covers what is behind it.
        for _, x, top, image in sorted([*self._props, *characters], key=lambda item: item[0]):
            position = self.camera.to_view((x, top))
            if view.colliderect((position, image.get_size())):
                self._world.blit(image, position)

    def _draw_vfx(self) -> None:
        """Reserved layer: projectiles, particles, floating numbers."""

    def _draw_lighting_and_fog(self) -> None:
        """Reserved layer: lighting and fog of war."""

    def _sprite_rect(self, actor: Actor) -> pygame.Rect:
        """World rect of a character frame, anchored at the feet (bottom of its tile)."""
        x, y = actor.pixel()
        return pygame.Rect(
            x + (TILE_SIZE - FRAME_WIDTH) // 2, y + TILE_SIZE - FRAME_HEIGHT,
            FRAME_WIDTH, FRAME_HEIGHT,
        )

    def _draw_names(self, surface: pygame.Surface) -> None:
        for npc_id, actor in self._npcs.items():
            rect = self._sprite_rect(actor)
            x, y = self.camera.to_view((rect.centerx, rect.top))
            label = self._font_small.render(self._npc_names[npc_id], True, _TEXT_PRIMARY)
            box = label.get_rect(midbottom=(x * WORLD_SCALE, y * WORLD_SCALE))
            pygame.draw.rect(surface, _PANEL_BG, box.inflate(10, 6), border_radius=5)
            surface.blit(label, box)

    def _draw_portraits(self, surface: pygame.Surface) -> None:
        self.portrait_rects = []
        for index, member in enumerate(self.campaign.active_party):
            frame = pygame.Rect(12 + index * 86, 12, 80, 100)
            self.portrait_rects.append(frame)
            is_leader = member.id == self.campaign.player.id
            pygame.draw.rect(surface, _PANEL_BG, frame, border_radius=8)
            pygame.draw.rect(
                surface, _GOLD if is_leader else _PANEL_BORDER, frame, width=2, border_radius=8
            )
            portrait = self.assets.get_sprite(member.sprite_id, (_PORTRAIT_SIZE, _PORTRAIT_SIZE))
            surface.blit(portrait, (frame.x + 4, frame.y + 4))

            bar = pygame.Rect(frame.x + 4, frame.y + 80, _PORTRAIT_SIZE, 15)
            ratio = max(0.0, min(1.0, member.hp / member.max_hp)) if member.max_hp else 0.0
            pygame.draw.rect(surface, _VOID, bar)
            color = _GREEN if ratio > 0.5 else (_AMBER if ratio > 0.25 else _RED)
            pygame.draw.rect(surface, color, (bar.x, bar.y, int(bar.width * ratio), bar.height))
            text = self._font_small.render(f"{member.hp}/{member.max_hp}", True, _TEXT_PRIMARY)
            shadow = self._font_small.render(f"{member.hp}/{member.max_hp}", True, _VOID)
            surface.blit(shadow, text.get_rect(center=(bar.centerx + 1, bar.centery + 2)))
            surface.blit(text, text.get_rect(center=(bar.centerx, bar.centery + 1)))

    def _draw_header(self, surface: pygame.Surface) -> None:
        title = self._font_body.render(self.map_name, True, _GOLD)
        hint = self._font_small.render(
            "WASD / Arrows or click to move  |  E / Space to talk  |  C party  |  Esc menu",
            True, _TEXT_MUTED,
        )
        width = max(title.get_width(), hint.get_width()) + 24
        box = pygame.Rect(surface.get_width() - width - 12, 12, width, 52)
        pygame.draw.rect(surface, _PANEL_BG, box, border_radius=8)
        surface.blit(title, (box.right - title.get_width() - 12, box.y + 8))
        surface.blit(hint, (box.right - hint.get_width() - 12, box.y + 32))


def _draw_mud(surface: pygame.Surface, rect: pygame.Rect, x: int, y: int) -> None:
    surface.fill(_MUD, rect)
    for i in range(3):
        px = rect.x + (x * 23 + y * 31 + i * 13) % 18
        py = rect.y + (x * 41 + y * 7 + i * 10) % 24
        pygame.draw.ellipse(surface, _MUD_DARK, (px, py, 14, 7))
        pygame.draw.line(surface, _MUD_SHINE, (px + 3, py + 2), (px + 8, py + 2))


def _draw_rim(surface: pygame.Surface, left: int, top: int, dx: int, dy: int) -> None:
    """Bright edge on the higher tile, on the side that drops."""
    last = TILE_SIZE - 3
    if dx:
        rect = (left + (last if dx > 0 else 0), top, 3, TILE_SIZE)
    else:
        rect = (left, top + (last if dy > 0 else 0), TILE_SIZE, 3)
    surface.fill(_RIM, rect)


def _draw_cliff(surface: pygame.Surface, left: int, top: int, levels: int) -> None:
    """Rock face below a ledge, taller for bigger drops."""
    height = min(levels * _CLIFF_HEIGHT_PER_LEVEL, TILE_SIZE - 8)
    surface.fill(_CLIFF, (left, top, TILE_SIZE, height))
    for x in range(left + 4, left + TILE_SIZE, 8):
        surface.fill(_CLIFF_DARK, (x, top, 2, height))
    surface.fill(_CLIFF_DARK, (left, top + height - 2, TILE_SIZE, 2))
    surface.fill((0, 0, 0, 80), (left, top + height, TILE_SIZE, 5))


def _draw_side_shadow(surface: pygame.Surface, left: int, top: int, dx: int, dy: int) -> None:
    """Shadow on the lower tile, next to the higher one."""
    if dx:
        rect = (left + (TILE_SIZE - 7 if dx > 0 else 0), top, 7, TILE_SIZE)
    else:
        rect = (left, top + TILE_SIZE - 5, TILE_SIZE, 5)
    surface.fill((0, 0, 0, 100), rect)


def _prop_surface(tile: Tile) -> pygame.Surface:
    builders = {
        "wall": _rock_surface,
        "wood_wall": _timber_surface,
        "tree": _tree_surface,
        "table": _table_surface,
        "pillar": _pillar_surface,
    }
    fallback = _rock_surface if tile.cover is Cover.FULL else _pillar_surface
    return builders.get(tile.terrain, fallback)()


def _draw_planks(surface: pygame.Surface, rect: pygame.Rect, x: int, y: int) -> None:
    """Indoor floor: four boards per tile with staggered joints."""
    surface.fill(_PLANK, rect)
    for board in range(4):
        top = rect.y + board * 8
        surface.fill(_PLANK_LINE, (rect.x, top + 7, TILE_SIZE, 1))
        joint = (x * 13 + y * 7 + board * 11) % TILE_SIZE
        surface.fill(_PLANK_LINE, (rect.x + joint, top, 1, 7))


def _block_surface(top: Color, front: Color, line: Color) -> pygame.Surface:
    """A block taller than its tile: a lit top face above a front face."""
    block = pygame.Surface((TILE_SIZE, TILE_SIZE + _WALL_RISE))
    block.fill(top, (0, 0, TILE_SIZE, TILE_SIZE))
    block.fill(front, (0, TILE_SIZE, TILE_SIZE, _WALL_RISE))
    block.fill(line, (0, TILE_SIZE, TILE_SIZE, 2))
    return block


def _rock_surface() -> pygame.Surface:
    rock = _block_surface(_ROCK_TOP, _ROCK, _ROCK_LINE)
    pygame.draw.lines(rock, _ROCK, False, [(3, 9), (10, 5), (19, 11), (28, 7)], 2)
    pygame.draw.lines(rock, _ROCK, False, [(5, 24), (13, 19), (20, 26), (27, 22)], 2)
    pygame.draw.lines(rock, _ROCK_LINE, False, [(9, 34), (13, 40), (11, 47)], 1)
    pygame.draw.lines(rock, _ROCK_LINE, False, [(24, 34), (20, 41), (23, 47)], 1)
    return rock


def _timber_surface() -> pygame.Surface:
    wall = _block_surface(_TIMBER_TOP, _PLASTER, _TIMBER_LINE)
    pygame.draw.rect(wall, _TIMBER_LINE, (0, 0, TILE_SIZE, TILE_SIZE), width=1)
    wall.fill(_TIMBER, (0, TILE_SIZE + 2, 4, _WALL_RISE - 2))
    wall.fill(_TIMBER, (TILE_SIZE - 4, TILE_SIZE + 2, 4, _WALL_RISE - 2))
    wall.fill(_TIMBER, (0, TILE_SIZE + _WALL_RISE - 4, TILE_SIZE, 4))
    return wall


def _tree_surface() -> pygame.Surface:
    tree = pygame.Surface((TILE_SIZE, TILE_SIZE * 2 - 8), pygame.SRCALPHA)
    base = tree.get_height()
    pygame.draw.ellipse(tree, (0, 0, 0, 90), (3, base - 12, 27, 11))
    tree.fill(_TRUNK, (13, base - 24, 7, 20))
    for color, center, radius in (
        (_LEAF_DARK, (16, 24), 15),
        (_LEAF, (15, 18), 13),
        (_LEAF_LIGHT, (12, 12), 7),
    ):
        pygame.draw.circle(tree, color, center, radius)
    return tree


def _table_surface() -> pygame.Surface:
    table = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
    pygame.draw.ellipse(table, (0, 0, 0, 80), (2, 22, 28, 9))
    for leg in (5, 24):
        table.fill(_TABLE_EDGE, (leg, 18, 3, 11))
    pygame.draw.rect(table, _TABLE_EDGE, (1, 8, 30, 15), border_radius=3)
    pygame.draw.rect(table, _TABLE_TOP, (1, 6, 30, 13), border_radius=3)
    table.fill((206, 206, 214), (9, 7, 5, 6))
    table.fill((232, 190, 90), (19, 10, 7, 4))
    return table


def _pillar_surface() -> pygame.Surface:
    """A round column, narrower than a wall so the floor shows around it."""
    pillar = pygame.Surface((TILE_SIZE, TILE_SIZE + _WALL_RISE), pygame.SRCALPHA)
    pygame.draw.ellipse(pillar, (0, 0, 0, 90), (3, 34, 28, 13))
    pygame.draw.rect(pillar, _WALL_LINE, (7, 10, 18, 31))
    pygame.draw.rect(pillar, _WALL_FRONT, (8, 10, 16, 30))
    pygame.draw.rect(pillar, _WALL_TOP, (11, 10, 5, 30))
    pygame.draw.ellipse(pillar, _WALL_LINE, (7, 35, 18, 9))
    pygame.draw.ellipse(pillar, _WALL_FRONT, (8, 35, 16, 8))
    pygame.draw.ellipse(pillar, _WALL_TOP, (5, 3, 22, 13))
    pygame.draw.ellipse(pillar, _WALL_LINE, (5, 3, 22, 13), width=1)
    return pillar
