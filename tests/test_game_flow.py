"""Headless playthroughs of the real game flow: creation, the world, combat, Game Over."""

from __future__ import annotations

import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from fenrigaard.core.combat import build_starter_party
from fenrigaard.core.grid import Position
from fenrigaard.core.models import CombatOutcome
from fenrigaard.ui.app import GameApp
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.combat_scene import CombatScene
from fenrigaard.ui.game_over_scene import GameOverScene
from fenrigaard.ui.world_scene import WorldScene

_FRAME = 1 / 60


class Game:
    """Drives `GameApp` with input events only, apart from deciding who wins a fight."""

    def __init__(self, screen: pygame.Surface, seed: int = 11) -> None:
        self.screen = screen
        self.app = GameApp(window_size=screen.get_size(), rng=random.Random(seed))
        self.app.load_content()
        self.app._open_char_creation()
        self.create_hero()

    def create_hero(self) -> None:
        assert isinstance(self.app.active_scene, CharCreationScene)
        assert self.app.game_data is not None
        self.app.active_scene.on_character_created(build_starter_party(self.app.game_data)[0])
        self.render()

    @property
    def scene(self) -> WorldScene:
        assert isinstance(self.app.active_scene, WorldScene), type(self.app.active_scene)
        return self.app.active_scene

    @property
    def map_id(self) -> str:
        return self.scene.world.current_map_id

    @property
    def position(self) -> Position:
        return self.scene.world.current.leader_position

    def render(self) -> None:
        assert self.app.active_scene is not None
        self.app.active_scene.render(self.screen)

    def send(self, event_type: int, **attributes: object) -> None:
        assert self.app.active_scene is not None
        self.app.active_scene.handle_event(pygame.event.Event(event_type, attributes))
        self.render()

    def key(self, key: int) -> None:
        self.send(pygame.KEYDOWN, key=key)

    def click(self, pos: tuple[int, int]) -> None:
        self.send(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)

    def run(self, seconds: float = 0.5) -> None:
        for _ in range(round(seconds / _FRAME)):
            assert self.app.active_scene is not None
            self.app.active_scene.update(_FRAME)
        self.render()

    def walk_to(self, tile: Position) -> None:
        """Click toward `tile` until something opens, the map changes, or we arrive."""
        start_map = self.map_id
        for _ in range(3):
            if self.scene.overlay.is_open or self.map_id != start_map or self.position == tile:
                return
            self.click(self.scene.view.tile_screen_position(tile))
            self.run(8.0)

    def talk_to(self, npc_id: str) -> None:
        self.click(self.scene.view.tile_screen_position(self.scene.world.current.npc_positions[npc_id]))
        self.run(8.0)
        assert self.scene.overlay.is_open

    def read_on(self) -> None:
        """Dismiss dice and text until choices appear or the dialogue closes."""
        for _ in range(30):
            scene = self.app.active_scene
            if not isinstance(scene, WorldScene):
                return
            if not scene.overlay.is_open or scene.overlay.visible_choices():
                return
            self.key(pygame.K_SPACE)
        raise AssertionError("dialogue did not progress")

    def pick(self, choice_id: str) -> None:
        self.click(self.scene.overlay.choice_rects[choice_id].center)
        self.read_on()

    def fight_to_surrender(self) -> None:
        """Leave one wounded goblin standing, then attack with the keyboard until it yields."""
        combat = self.app.active_scene
        assert isinstance(combat, CombatScene)

        def play_until_player_turn() -> None:
            for _ in range(200):
                if combat.dice_showcase.is_active:
                    self.key(pygame.K_SPACE)
                elif combat.is_player_turn:
                    return
                else:
                    self.run(0.2)
            raise AssertionError("no player turn")

        # Only on a player turn, so the active combatant is never one of the removed.
        play_until_player_turn()
        enemies = [c for c in combat.state.combatants.values() if c.team == "enemy"]
        goblin = next(c for c in enemies if c.template_id == "goblin")
        for enemy in enemies:
            enemy.hp = 1 if enemy is goblin else 0
        for _ in range(40):
            if combat.state.outcome is not CombatOutcome.ONGOING:
                break
            play_until_player_turn()
            self.key(pygame.K_RETURN)
        assert combat.state.surrendered_enemy_id == goblin.id
        while combat.dice_showcase.is_active:
            self.key(pygame.K_SPACE)
        self.click(combat.return_tavern_button_rect.center)

    def finish_combat(self, outcome: CombatOutcome) -> None:
        """Decide the fight on screen and leave through its banner button."""
        combat = self.app.active_scene
        assert isinstance(combat, CombatScene)
        combat.dice_showcase.clear()
        combat.state.outcome = outcome
        self.render()
        self.click(combat.return_tavern_button_rect.center)


@pytest.fixture
def screen() -> pygame.Surface:
    pygame.init()
    yield pygame.display.set_mode((1280, 720))
    pygame.quit()


def test_full_journey_on_foot_from_the_tavern_and_back(screen: pygame.Surface) -> None:
    game = Game(screen)
    assert game.map_id == "tavern"

    # The door is locked until Martha has been heard.
    game.walk_to((9, 11))
    assert game.map_id == "tavern" and game.scene.overlay.is_open
    game.key(pygame.K_SPACE)

    game.talk_to("innkeeper")
    spot = game.position
    game.pick("depart_immediately")
    assert not game.scene.overlay.is_open
    assert game.position == spot and game.map_id == "tavern"

    # Now resolved, the innkeeper offers the long rest instead.
    game.scene.campaign.player.hp = 1
    game.key(pygame.K_e)
    game.run(0.1)
    assert game.scene.campaign.player.hp == game.scene.campaign.player.max_hp
    game.key(pygame.K_SPACE)
    game.read_on()

    game.walk_to((9, 10))
    game.walk_to((9, 11))
    assert game.map_id == "forest"

    # Crossroads: fight, win by surrender, and show mercy.
    game.walk_to((12, 8))
    assert game.scene.overlay.event_id == "forest_crossroads"
    ambush_spot = game.position
    game.pick("charge_ambush")
    assert game.app.active_scene.state.surrender_enemy_id == "goblin"
    game.fight_to_surrender()
    assert game.scene.overlay.session.node_id == "crossroads_surrender"
    assert game.position == ambush_spot
    game.pick("spare_and_release")
    game.read_on()
    assert not game.scene.overlay.is_open
    assert game.scene.view.npc_ids == ()

    game.walk_to((23, 8))
    assert game.scene.overlay.event_id == "wayside_shrine"
    game.pick("skirt_shrine")
    game.read_on()

    game.walk_to((31, 8))
    game.walk_to((33, 8))
    assert game.map_id == "cavern_entrance"

    game.walk_to((16, 7))
    assert game.scene.overlay.event_id == "cavern_gate"
    game.pick("use_scout_password")
    game.read_on()
    assert game.scene.summary is not None

    game.key(pygame.K_SPACE)
    assert game.scene.summary is None and game.map_id == "tavern"
    assert game.scene.world.resolved_events == frozenset()
    assert "spared_goblin_scout" in game.scene.campaign.story_flags
    assert "innkeeper" in game.scene.view.npc_ids


def test_training_skirmish_defeat_leads_to_game_over_and_a_new_hero(
    screen: pygame.Surface,
) -> None:
    game = Game(screen)
    old_scene = game.scene

    # Escape declines the drill.
    game.talk_to("training_master")
    game.key(pygame.K_ESCAPE)
    assert game.app.active_scene is old_scene and not old_scene.overlay.is_open

    game.key(pygame.K_e)
    game.run(0.1)
    game.read_on()
    combat = game.app.active_scene
    assert isinstance(combat, CombatScene)
    assert combat.handles_escape
    state = combat.state
    game.key(pygame.K_r)
    assert combat.state is state

    game.finish_combat(CombatOutcome.DEFEAT)
    assert isinstance(game.app.active_scene, GameOverScene)
    game.key(pygame.K_ESCAPE)
    assert isinstance(game.app.active_scene, GameOverScene)

    game.key(pygame.K_RETURN)
    game.create_hero()
    assert game.scene is not old_scene
    assert game.scene.world.resolved_events == frozenset()


def test_won_skirmish_returns_to_the_same_tile_with_the_fallen_at_one_hp(
    screen: pygame.Surface,
) -> None:
    game = Game(screen)
    game.talk_to("training_master")
    spot = game.position
    game.read_on()
    combat = game.app.active_scene
    assert isinstance(combat, CombatScene)
    fallen = game.app.campaign.active_party[1]
    combat.state.combatants[fallen.id].hp = 0

    game.finish_combat(CombatOutcome.VICTORY)

    assert game.position == spot
    assert fallen.hp == 1


def test_escape_and_c_open_and_close_the_menus(screen: pygame.Surface) -> None:
    game = Game(screen)
    start = game.position

    game.key(pygame.K_c)
    assert game.scene.sheet_open
    game.key(pygame.K_d)
    game.run(0.5)
    assert game.position == start
    game.key(pygame.K_ESCAPE)
    assert not game.scene.sheet_open and game.scene.pause_menu is None

    game.key(pygame.K_ESCAPE)
    assert game.scene.pause_menu is not None
    game.key(pygame.K_ESCAPE)
    assert game.scene.pause_menu is None

    game.key(pygame.K_ESCAPE)
    game.click(game.scene.pause_menu.button_rects["quit"].center)
    assert game.app.quit_requested

    game.key(pygame.K_ESCAPE)
    game.click(game.scene.pause_menu.button_rects["new_hero"].center)
    assert isinstance(game.app.active_scene, CharCreationScene)


def test_escape_never_abandons_a_running_event(screen: pygame.Surface) -> None:
    game = Game(screen)
    game.talk_to("innkeeper")

    game.key(pygame.K_ESCAPE)
    game.key(pygame.K_c)

    assert game.scene.overlay.event_id == "tavern_rumors"
    assert game.scene.pause_menu is None and not game.scene.sheet_open


def test_app_loop_quits_from_the_pause_menu(monkeypatch: pytest.MonkeyPatch) -> None:
    app = GameApp(data_dir=Path(__file__).resolve().parents[1] / "data")
    frames: list[int] = []

    def fake_get() -> list[pygame.event.Event]:
        frames.append(len(frames))
        if len(frames) == 1:
            assert app.game_data is not None
            app._on_character_created(build_starter_party(app.game_data)[0])
        keys = [pygame.K_ESCAPE, pygame.K_UP, pygame.K_RETURN]
        return [pygame.event.Event(pygame.KEYDOWN, {"key": key}) for key in keys]

    monkeypatch.setattr(pygame.event, "get", fake_get)
    app.run(max_frames=10)

    assert app.quit_requested and len(frames) == 1


def test_key_pressed_while_stepping_onto_a_locked_exit_does_not_stay_held(
    screen: pygame.Surface,
) -> None:
    game = Game(screen)
    game.walk_to((9, 10))
    game.click(game.scene.view.tile_screen_position((9, 11)))
    game.run(0.05)
    assert game.position == (9, 11) and not game.scene.overlay.is_open

    game.key(pygame.K_w)  # pressed before the step ends and the message opens
    game.run(0.5)
    assert game.scene.overlay.is_open
    game.send(pygame.KEYUP, key=pygame.K_w)
    game.key(pygame.K_SPACE)
    game.run(1.0)

    assert not game.scene.overlay.is_open
    assert game.position == (9, 11)


def test_escape_still_quits_from_character_creation(monkeypatch: pytest.MonkeyPatch) -> None:
    app = GameApp()
    frames: list[int] = []

    def fake_get() -> list[pygame.event.Event]:
        frames.append(len(frames))
        assert isinstance(app.active_scene, CharCreationScene)
        return [pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE})]

    monkeypatch.setattr(pygame.event, "get", fake_get)
    app.run(max_frames=10)

    assert len(frames) == 1
