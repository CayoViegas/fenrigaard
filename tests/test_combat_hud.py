"""Headless smoke tests for combat on the map, driven by ordinary input events."""

from __future__ import annotations

import os
import random
from dataclasses import replace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from fenrigaard.core import turns
from fenrigaard.core.battle import start_map_battle
from fenrigaard.core.character_creation import build_companion_combatant
from fenrigaard.core.maps import Behavior, ParticipantDef
from fenrigaard.core.models import CombatOutcome
from fenrigaard.core.party import create_campaign
from fenrigaard.core.pathfinding import chebyshev
from fenrigaard.core.world import WorldState
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps
from fenrigaard.ui.app import resolve_project_root
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_hud import CombatHud
from fenrigaard.ui.exploration_scene import ExplorationScene

ROOT = resolve_project_root()
_FRAME = 0.1


@pytest.fixture
def screen():
    pygame.init()
    yield pygame.display.set_mode((1280, 720))
    pygame.quit()


def make_hud(finished: list[CombatOutcome], seed: int = 3, coward: bool = False) -> CombatHud:
    data = load_game_data(ROOT / "data")
    maps = load_maps(ROOT / "data", data.events, data)
    if coward:  # No shipped map has one, so a bystander is added next to the western exit.
        forest = maps["forest"]
        bystander = ParticipantDef("merchant", "merchant", Behavior.COWARD, None, (2, 8), None)
        encounter = replace(forest.encounters[0], participants=(bystander,))
        maps["forest"] = replace(forest, encounters=(encounter,))
    template = next(t for t in data.companions.values() if t.class_id == "fighter")
    hero = build_companion_combatant(template, data)
    hero.id = "hero"
    campaign = create_campaign(hero, data)
    world = WorldState(maps, "forest")
    state = world.current
    view = ExplorationScene(
        state, world.current_map, campaign, AssetProvider(ROOT / "assets"),
        CharacterSprites(ROOT / "assets"), on_request=lambda request: None,
    )
    state.leave()
    state.enter((8, 8))
    rng = random.Random(seed)
    battle = start_map_battle(state, world.current_map, "goblin_ambush", campaign, data, rng)
    return CombatHud(view, battle, world.current_map, data, on_finished=finished.append, rng=rng)


def press(hud: CombatHud, key: int) -> None:
    hud.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
    hud.handle_event(pygame.event.Event(pygame.KEYUP, key=key))


def click(hud: CombatHud, position: tuple[int, int], button: int = 1) -> None:
    hud.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=position))
    hud.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=position, button=button))


def advance(hud: CombatHud, screen: pygame.Surface, frames: int = 600) -> None:
    """Run until the player may act or the fight ends, confirming every die."""
    for _ in range(frames):
        hud.update(_FRAME)
        hud.render(screen)
        if hud.showcase.is_active:
            press(hud, pygame.K_SPACE)
        elif hud.can_command or (
            not hud.is_busy and hud.battle.combat.outcome is not CombatOutcome.ONGOING
        ):
            for _ in range(10):  # Let the camera and the end turn lock settle.
                hud.update(_FRAME)
            hud.render(screen)
            return
    raise AssertionError("The HUD never became ready.")


def test_click_moves_and_space_ends_the_turn(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    actor = hud.shown_id
    battle = hud.battle
    here = battle.positions[actor]
    destination = min(turns.reachable(battle), key=lambda p: (chebyshev(p, here) != 1, p))

    click(hud, hud.tile_screen_position(destination))
    advance(hud, screen)

    assert battle.positions[actor] == destination
    assert battle.turn.movement_left < turns.BASE_MOVEMENT

    press(hud, pygame.K_SPACE)
    advance(hud, screen)

    assert turns.active(battle).team == "party"
    assert len(hud.log) > len(battle.combat.combatants)


def test_invalid_target_explains_why(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    ally = next(
        cid for cid in hud.battle.positions
        if cid != hud.shown_id and hud.battle.combat.combatants[cid].team == "party"
    )

    click(hud, hud.tile_screen_position(hud.battle.positions[ally]))

    assert "is not an enemy" in hud.log[-1][0]
    assert not hud.battle.turn.action_used


def test_dash_adds_movement_and_cannot_be_repeated(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    key = pygame.K_1 + hud.choices.index("dash")

    press(hud, key)
    advance(hud, screen)
    press(hud, key)

    assert hud.battle.turn.movement_left == 2 * turns.BASE_MOVEMENT
    assert "already used" in hud.log[-1][0]


def test_right_click_cancels_the_selection(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    assert hud.wants_escape  # A turn starts with its first attack selected.

    click(hud, (600, 300), button=3)

    assert hud.selected is None and not hud.wants_escape


def test_a_provoking_move_plays_the_opportunity_attack(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    battle = hud.battle
    actor = battle.combat.combatants[hud.shown_id]
    destination = next(
        tile for tile in turns.reachable(battle)
        if turns.provoking_steps(battle, tile) and _click_tile(hud, tile)
    )
    advance(hud, screen)

    assert any("moves away" in message for message, _ in hud.log)
    assert not actor.is_alive or battle.positions[actor.id] == destination
    assert hud.shown_hp(actor.id) == actor.hp


def test_a_coward_leaves_the_map_and_the_turn_order(screen) -> None:
    hud = make_hud([], coward=True)

    for _ in range(12):
        advance(hud, screen)
        if "ally_merchant" in hud.battle.gone:
            break
        press(hud, pygame.K_SPACE)

    assert "ally_merchant" in hud.battle.gone
    assert any("flees the fight" in message for message, _ in hud.log)


def test_revive_brings_an_adjacent_ally_back(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    battle = hud.battle
    ally = next(
        cid for cid in battle.positions
        if cid != hud.shown_id
        and battle.combat.combatants[cid].team == "party"
        and chebyshev(battle.positions[cid], battle.positions[hud.shown_id]) == 1
    )
    battle.combat.combatants[ally].hp = 0

    press(hud, pygame.K_1 + hud.choices.index("revive"))
    click(hud, hud.tile_screen_position(battle.positions[ally]))
    advance(hud, screen)

    assert battle.combat.combatants[ally].hp == 1 == hud.shown_hp(ally)
    assert battle.turn.bonus_used


def test_a_self_action_is_confirmed_by_pressing_its_key_again(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    while "second_wind" not in hud.choices:  # Pass until the fighter is up.
        press(hud, pygame.K_SPACE)
        advance(hud, screen)
    key = pygame.K_1 + hud.choices.index("second_wind")

    press(hud, key)
    assert not hud.battle.turn.bonus_used
    press(hud, key)
    advance(hud, screen)

    assert hud.battle.turn.bonus_used


def test_the_die_holds_back_the_result_until_it_settles(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    wizard = "fire_bolt"
    while wizard not in hud.choices:  # Pass until someone can shoot.
        press(hud, pygame.K_SPACE)
        advance(hud, screen)
    battle = hud.battle
    target = turns.valid_targets(battle, wizard)[0].id
    before = hud.shown_hp(target)
    press(hud, pygame.K_1 + hud.choices.index(wizard))
    click(hud, hud.tile_screen_position(battle.positions[target]))
    hud.update(_FRAME)
    hud.render(screen)

    assert hud.showcase.is_active and hud.showcase.is_rolling_phase
    assert hud.shown_hp(target) == before and not hud.popups

    for _ in range(30):
        hud.update(_FRAME)
    hud.render(screen)
    assert hud.showcase.is_active  # Waits for the player.
    assert hud.shown_hp(target) == battle.combat.combatants[target].hp
    click(hud, hud.showcase.continue_button_rect.center)
    assert not hud.showcase.is_active

    hud.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=2))
    hud.render(screen)


def test_consecutive_steps_are_walked_without_a_standing_frame(screen) -> None:
    hud = make_hud([])
    advance(hud, screen)
    battle = hud.battle
    reach = turns.reachable(battle)
    destination = next(
        tile for tile, move in reach.items()
        if len(move.path) >= 3 and not turns.provoking_steps(battle, tile) and _click_tile(hud, tile)
    )
    actor = hud._figures[hud.shown_id].actor

    moving = []
    for _ in range(200):
        hud.update(1 / 60)
        if not hud.is_busy:
            break
        moving.append(actor.is_moving)

    assert actor.end == destination
    first, last = moving.index(True), len(moving) - 1 - moving[::-1].index(True)
    assert all(moving[first : last + 1])


@pytest.mark.parametrize("seed", [1, 2])
def test_a_whole_fight_can_be_played_to_the_end(screen, seed: int) -> None:
    finished: list[CombatOutcome] = []
    hud = make_hud(finished, seed=seed)
    battle = hud.battle

    for _ in range(300):
        advance(hud, screen)
        if battle.combat.outcome is not CombatOutcome.ONGOING:
            break
        _play_one_order(hud)
    press(hud, pygame.K_SPACE)
    press(hud, pygame.K_SPACE)

    assert finished == [battle.combat.outcome]
    assert battle.combat.outcome is not CombatOutcome.ONGOING
    for cid, combatant in battle.combat.combatants.items():
        if cid in battle.positions:
            assert hud.shown_hp(cid) == combatant.hp


def _play_one_order(hud: CombatHud) -> None:
    """Attack if possible, otherwise walk toward the closest enemy, otherwise pass."""
    battle = hud.battle
    foes = [
        cid for cid in battle.positions
        if battle.combat.combatants[cid].team == "enemy"
    ]
    if hud.selected in battle.data.actions and not battle.turn.action_used:
        targets = turns.valid_targets(battle, hud.selected)
        if targets and _click_tile(hud, battle.positions[targets[0].id]):
            return
    reach = turns.reachable(battle)
    here = battle.positions[hud.shown_id]

    def distance(position):
        return min(chebyshev(position, battle.positions[f]) for f in foes)

    if reach:
        best = min(reach, key=lambda p: (distance(p), reach[p].cost, p))
        if distance(best) < distance(here) and _click_tile(hud, best):
            return
    press(hud, pygame.K_SPACE)


def _click_tile(hud: CombatHud, tile) -> bool:
    """Click a tile if it is in the area between the panels."""
    x, y = hud.tile_screen_position(tile)
    if not (0 <= x < 1280 and 100 <= y < 550):
        return False
    click(hud, (x, y))
    return True
