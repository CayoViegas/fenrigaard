"""Headless playthroughs of the real game flow: creation, the world, combat, Game Over."""

from __future__ import annotations

import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from fenrigaard.core import turns
from fenrigaard.core.combat import build_starter_party
from fenrigaard.core.grid import Position
from fenrigaard.core.models import CombatOutcome
from fenrigaard.core.pathfinding import chebyshev
from fenrigaard.ui.app import GameApp
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.combat_hud import CombatHud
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

    @property
    def hud(self) -> CombatHud:
        assert self.scene.hud is not None
        return self.scene.hud

    def await_turn(self) -> None:
        """Run the fight until a hero may act or it is over, confirming every die."""
        hud = self.hud
        for _ in range(600):
            self.run(0.1)
            if hud.showcase.is_active:
                self.key(pygame.K_SPACE)
            elif hud.can_command or (
                not hud.is_busy and hud.battle.combat.outcome is not CombatOutcome.ONGOING
            ):
                self.run(0.5)  # The camera and the end turn lock settle.
                return
        raise AssertionError("no player turn")

    def play_one_order(self, goal: str) -> None:
        """Attack `goal` if possible, otherwise walk toward it, otherwise end the turn."""
        hud, battle = self.hud, self.hud.battle
        for index, choice in enumerate(hud.choices):
            data = self.app.game_data.actions.get(choice)
            if data is None or data.damage_dice is None:
                continue
            if turns.action_error(battle, choice) or turns.target_error(battle, choice, goal):
                continue
            self.key(pygame.K_1 + index)
            self.click(hud.tile_screen_position(battle.positions[goal]))
            return
        here, there = battle.positions[hud.shown_id], battle.positions[goal]
        closer = [p for p in turns.reachable(battle) if chebyshev(p, there) < chebyshev(here, there)]
        for tile in sorted(closer, key=lambda p: (chebyshev(p, there), p))[:8]:
            self.click(hud.tile_screen_position(tile))
            if battle.positions[hud.shown_id] == tile or hud.is_busy:
                return
        self.key(pygame.K_SPACE)

    def fight_to_surrender(self) -> Position:
        """Leave one wounded goblin standing and attack until it yields.

        Returns the tile the leader ends the fight on.
        """
        self.await_turn()
        hud, battle = self.hud, self.hud.battle
        combatants = battle.combat.combatants
        goblin = next(cid for cid, c in combatants.items() if c.template_id == "goblin")
        for cid, combatant in combatants.items():
            if combatant.team == "enemy":
                combatant.hp = 1 if cid == goblin else 0
                if cid != goblin:
                    battle.grid.remove(battle.positions.pop(cid))
        for member in (c for c in combatants.values() if c.team == "party"):
            member.hp = member.max_hp = 500  # The goblin is not to win this one.
        for _ in range(60):
            if battle.combat.outcome is not CombatOutcome.ONGOING:
                break
            self.play_one_order(goblin)
            self.await_turn()
        assert battle.combat.surrendered_enemy_id == goblin
        end = battle.positions["party_fighter"]  # The leader built by these tests.
        self.click(hud.continue_rect.center)
        return end

    def finish_combat(self, outcome: CombatOutcome) -> None:
        """Decide the fight on screen and leave through its banner button."""
        self.await_turn()
        hud = self.hud
        hud.battle.combat.outcome = outcome
        self.render()
        self.click(hud.continue_rect.center)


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
    # The fight is on this very map, with the companions beside the leader.
    assert game.map_id == "forest" and game.hud.battle.positions["party_fighter"] == ambush_spot
    assert len(game.hud.battle.positions) == 4 + 3
    assert game.hud.battle.combat.surrender_enemy_id == "goblin"
    end = game.fight_to_surrender()
    assert game.scene.hud is None
    assert game.scene.overlay.session.node_id == "crossroads_surrender"
    assert game.position == end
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


def test_drill_is_fought_on_the_practice_map_and_returns_the_party(
    screen: pygame.Surface,
) -> None:
    game = Game(screen)
    game.talk_to("training_master")
    spot = game.position
    game.read_on()
    assert game.map_id == "practice"
    fallen = game.app.campaign.active_party[1]
    game.hud.battle.combat.combatants[fallen.id].hp = 0

    game.finish_combat(CombatOutcome.VICTORY)

    assert game.scene.hud is None
    assert game.map_id == "tavern" and game.position == spot
    assert fallen.hp == 1
    assert game.app.campaign.victories == 1
    # The drill can be taken again, on a fresh yard.
    game.key(pygame.K_e)
    game.run(0.1)
    game.read_on()
    assert game.map_id == "practice" and len(game.hud.battle.positions) == 6


def test_drill_defeat_leads_to_game_over_and_a_new_hero(screen: pygame.Surface) -> None:
    game = Game(screen)
    old_scene = game.scene

    # Escape declines the drill.
    game.talk_to("training_master")
    game.key(pygame.K_ESCAPE)
    assert old_scene.hud is None and not old_scene.overlay.is_open

    game.key(pygame.K_e)
    game.run(0.1)
    game.read_on()
    assert game.scene.hud is not None

    game.finish_combat(CombatOutcome.DEFEAT)
    assert isinstance(game.app.active_scene, GameOverScene)
    game.key(pygame.K_ESCAPE)
    assert isinstance(game.app.active_scene, GameOverScene)

    game.key(pygame.K_RETURN)
    game.create_hero()
    assert game.scene is not old_scene
    assert game.scene.world.resolved_events == frozenset()


def test_escape_cancels_the_selection_then_pauses_the_fight(screen: pygame.Surface) -> None:
    game = Game(screen)
    game.talk_to("training_master")
    game.read_on()
    game.await_turn()
    hud = game.hud
    assert hud.selected is not None

    game.key(pygame.K_ESCAPE)
    assert hud.selected is None and game.scene.pause_menu is None

    game.key(pygame.K_d)
    game.key(pygame.K_ESCAPE)
    assert game.scene.pause_menu is not None
    round_number, actor = hud.battle.combat.round_number, hud.shown_id
    game.key(pygame.K_SPACE)  # Resumes; it does not end the turn.
    assert game.scene.pause_menu is None and game.scene.hud is hud
    game.run(1.0)
    assert (hud.battle.combat.round_number, hud.shown_id) == (round_number, actor)
    offset = game.scene.view.camera.offset
    game.run(0.5)
    assert game.scene.view.camera.offset == offset  # The held pan key was dropped.

    game.key(pygame.K_c)
    assert not game.scene.sheet_open


def test_victory_at_the_gate_clears_the_raiders_and_continues_the_story(
    screen: pygame.Surface,
) -> None:
    game = Game(screen)
    world = game.scene.world
    world.current_map_id = "cavern_entrance"
    world._visit("cavern_entrance", (10, 7))
    game.scene.view = game.scene._build_view()
    game.walk_to((16, 7))
    game.pick("storm_the_gate")

    game.await_turn()
    for combatant in game.hud.battle.combat.combatants.values():
        if combatant.team == "enemy":
            combatant.hp = 0
    game.finish_combat(CombatOutcome.VICTORY)

    # The fallen are not drawn while the story goes on, and leave with their event.
    assert game.scene.overlay.session.node_id == "gate_entered_victory"
    assert game.scene.view.npc_ids == ()
    game.read_on()
    assert game.scene.world.current.npc_positions == {}
    assert game.scene.summary is not None


def test_recruited_merchant_fights_at_the_crossroads(screen: pygame.Surface) -> None:
    game = Game(screen)
    game.app.campaign.story_flags.add("merchant_recruited")
    game.talk_to("innkeeper")
    game.pick("depart_immediately")
    game.walk_to((9, 10))
    game.walk_to((9, 11))
    game.walk_to((12, 8))
    game.pick("charge_ambush")

    assert "ally_merchant" in game.hud.battle.positions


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
