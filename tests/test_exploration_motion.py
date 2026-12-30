"""Headless tests for step timing and the animated approach of a hostile NPC."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pathlib import Path

import pygame
import pytest

from fenrigaard.core.combat import build_starter_party
from fenrigaard.core.exploration import EventRequest, ExplorationState
from fenrigaard.core.grid import GridMap, Tile
from fenrigaard.core.maps import EventRef, MapData, NpcDef
from fenrigaard.core.party import create_campaign
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.exploration_scene import (
    DIAGONAL_STEP_DURATION,
    STEP_DURATION,
    ExplorationScene,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def display():
    pygame.init()
    pygame.display.set_mode((1280, 720))
    yield
    pygame.quit()


def make_scene(npcs=()):
    data = load_game_data(ROOT / "data")
    campaign = create_campaign(build_starter_party(data)[0], data)
    grid = GridMap([[Tile(is_walkable=True) for _ in range(12)] for _ in range(4)])
    map_data = MapData(id="m", name="M", grid=grid, spawn=(0, 0), npcs=npcs, triggers=())
    requests = []
    scene = ExplorationScene(
        ExplorationState(map_data),
        map_data,
        campaign,
        AssetProvider(ROOT / "assets"),
        CharacterSprites(ROOT / "assets"),
        on_request=requests.append,
    )
    return scene, requests


def press(scene, *keys):
    for key in keys:
        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def seconds_per_step(scene, *keys) -> float:
    """Hold keys and measure the time between the starts of two consecutive steps."""
    press(scene, *keys)
    elapsed, starts, position = 0.0, [], scene.state.leader_position
    while len(starts) < 3:
        scene.update(0.005)
        elapsed += 0.005
        if scene.state.leader_position != position:
            position = scene.state.leader_position
            starts.append(elapsed)
    return (starts[2] - starts[0]) / 2


def test_diagonal_steps_take_longer_than_straight_ones():
    straight = seconds_per_step(make_scene()[0], pygame.K_d)
    diagonal = seconds_per_step(make_scene()[0], pygame.K_d, pygame.K_s)

    assert straight == pytest.approx(STEP_DURATION, abs=0.01)
    assert diagonal == pytest.approx(DIAGONAL_STEP_DURATION, abs=0.01)


def test_the_event_opens_only_after_the_foe_has_walked_up():
    foe = NpcDef(
        "foe", "Foe", "goblin", (5, 0), (), "Halt!",
        event=EventRef("ambush", "start"), aggro_radius=4,
    )
    scene, requests = make_scene((foe,))
    press(scene, pygame.K_d)

    elapsed = 0.0
    while not requests and elapsed < 3.0:
        scene.update(0.01)
        elapsed += 0.01

    assert requests == [EventRequest("ambush", "start", "foe", "Foe")]
    assert scene.state.leader_position == (1, 0)
    assert scene.state.npc_positions["foe"] == (2, 0)
    assert elapsed > 3 * STEP_DURATION  # the leader's step, then the foe's three
