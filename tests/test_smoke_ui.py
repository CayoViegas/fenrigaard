"""Headless smoke tests for the pygame-ce presentation layer (no surface/draw mocks)."""

from __future__ import annotations

import ast
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from dnd2d.core.models import CombatOutcome
from dnd2d.data_loader.loader import load_game_data
from dnd2d.ui.app import GameApp, resolve_project_root
from dnd2d.ui.assets import AssetProvider
from dnd2d.ui.combat_scene import CombatScene

PROJECT_ROOT = resolve_project_root()
DATA_DIR = PROJECT_ROOT / "data"


@pytest.fixture
def headless_display() -> pygame.Surface:
    """Initialize a real dummy-driver pygame display surface for smoke testing."""
    pygame.init()
    surface = pygame.display.set_mode((1280, 720))
    yield surface
    pygame.quit()


def test_asset_provider_generates_and_caches_surfaces_for_all_data_sprites(
    headless_display: pygame.Surface,
) -> None:
    del headless_display
    data = load_game_data(DATA_DIR)
    provider = AssetProvider(PROJECT_ROOT / "assets")

    sprite_ids = [
        *(cls.sprite_id for cls in data.classes.values()),
        *(enemy.sprite_id for enemy in data.enemies.values()),
        "enemy_ancient_dragon",
    ]

    for sprite_id in sprite_ids:
        surf = provider.get_sprite(sprite_id, (64, 64))
        assert isinstance(surf, pygame.Surface)
        assert surf.get_size() == (64, 64)
        # Cached instance returned on second lookup
        assert provider.get_sprite(sprite_id, (64, 64)) is surf


def test_asset_provider_loads_disk_png_when_present(
    headless_display: pygame.Surface,
    tmp_path: Path,
) -> None:
    del headless_display
    sprites_dir = tmp_path / "sprites"
    sprites_dir.mkdir(parents=True)

    custom = pygame.Surface((32, 32), pygame.SRCALPHA)
    custom.fill((12, 234, 56, 255))
    pygame.image.save(custom, str(sprites_dir / "custom_hero.png"))

    provider = AssetProvider(tmp_path)
    loaded = provider.get_sprite("custom_hero", (48, 48))
    assert isinstance(loaded, pygame.Surface)
    assert loaded.get_size() == (48, 48)
    pixel = loaded.get_at((24, 24))
    assert (pixel.r, pixel.g, pixel.b) == (12, 234, 56)


def test_combat_scene_player_click_enemy_turns_render_and_restart(
    headless_display: pygame.Surface,
) -> None:
    data = load_game_data(DATA_DIR)
    assets = AssetProvider(PROJECT_ROOT / "assets")
    scene = CombatScene(
        data,
        assets,
        rng=random.Random(42),
        screen_size=headless_display.get_size(),
        enemy_turn_delay=0.2,
    )

    scene.render(headless_display)

    # Advance through any initial enemy turns and their dice showcases until player input is ready.
    steps = 0
    while (
        scene.state.outcome is CombatOutcome.ONGOING
        and (not scene.is_player_turn or scene.dice_showcase.is_active)
        and steps < 100
    ):
        if scene.dice_showcase.is_active:
            scene.dice_showcase.advance()
        else:
            scene.update(0.1)
        steps += 1

    assert scene.state.outcome is CombatOutcome.ONGOING
    assert scene.is_player_turn

    scene.render(headless_display)
    initial_log_len = len(scene.state.log)

    # Select first action via number key '1' and click a valid target card.
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
    assert scene.selected_action_id == scene.active_combatant.action_ids[0]

    valid_targets = scene.get_current_valid_targets()
    assert valid_targets
    target_rect = scene.card_rects[valid_targets[0].id]
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": target_rect.center})
    )
    assert len(scene.state.log) > initial_log_len

    # Tick through subsequent enemy turns and player Space/Enter actions until encounter ends.
    for _ in range(500):
        if scene.state.outcome is not CombatOutcome.ONGOING and not scene.dice_showcase.is_active:
            break
        if scene.dice_showcase.is_active:
            scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
        elif scene.is_player_turn:
            scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))
        else:
            scene.update(0.1)
        scene.render(headless_display)

    assert scene.state.outcome in (CombatOutcome.VICTORY, CombatOutcome.DEFEAT)
    assert not scene.dice_showcase.is_active
    scene.render(headless_display)

    # Restart by clicking the Victory/Defeat banner's New Random Fight button.
    previous_state = scene.state
    scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": scene.restart_button_rect.center},
        )
    )
    assert scene.state is not previous_state
    assert scene.state.outcome is CombatOutcome.ONGOING

    # Also verify 'R' shortcut starts a fresh fight.
    restarted_state = scene.state
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))
    assert scene.state is not restarted_state
    scene.render(headless_display)


def test_dice_showcase_phases_explicit_continue_popups_and_log_scroll(
    headless_display: pygame.Surface,
) -> None:
    data = load_game_data(DATA_DIR)
    assets = AssetProvider(PROJECT_ROOT / "assets")
    scene = CombatScene(
        data,
        assets,
        rng=random.Random(99),
        screen_size=headless_display.get_size(),
        enemy_turn_delay=0.3,
        roll_duration=0.4,
    )
    scene.render(headless_display)

    # Wait until a player turn starts (advancing past any initial enemy showcase).
    for _ in range(100):
        if scene.is_player_turn and not scene.dice_showcase.is_active:
            break
        if scene.dice_showcase.is_active:
            scene.dice_showcase.advance()
        else:
            scene.update(0.1)

    assert scene.is_player_turn
    assert not scene.dice_showcase.is_active

    # Trigger player action -> showcase enters rolling phase WITHOUT spoiling card HP or popups yet.
    default_target = scene.get_default_target()
    assert default_target is not None
    pre_action_hp = default_target.hp

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))
    assert scene.dice_showcase.is_active
    assert scene.dice_showcase.is_rolling_phase
    assert not scene.is_impact_resolved
    assert len(scene.popups) == 0
    assert scene.get_display_hp(default_target.id) == pre_action_hp
    scene.render(headless_display)

    # Clicking during rolling snaps to resolved result AND fires deferred card impact + popups.
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (640, 360)})
    )
    assert scene.dice_showcase.is_active
    assert scene.dice_showcase.is_waiting_continue
    assert scene.is_impact_resolved
    assert len(scene.popups) >= 1
    assert scene.get_display_hp(default_target.id) == scene.state.combatants[default_target.id].hp
    scene.render(headless_display)

    # Showcase holds indefinitely in result phase across many updates until Continue is clicked.
    log_before_wait = len(scene.state.log)
    for _ in range(30):
        scene.update(0.1)
    assert scene.dice_showcase.is_active
    assert scene.dice_showcase.is_waiting_continue
    assert len(scene.state.log) == log_before_wait

    # Clicking outside the Continue button does NOT accidentally dismiss the result.
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (10, 10)})
    )
    assert scene.dice_showcase.is_active

    # Clicking the rendered Continue button dismisses the showcase cleanly.
    continue_rect = scene.dice_showcase.continue_button_rect
    assert continue_rect.width > 0 and continue_rect.height > 0
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": continue_rect.center})
    )
    assert not scene.dice_showcase.is_active

    # Floating popups decay cleanly over clamped dt updates.
    for _ in range(30):
        scene.update(0.1)
        if scene.dice_showcase.is_active:
            scene.dice_showcase.skip()
    assert len(scene.popups) == 0

    # Mouse-wheel scrolling over the combat log updates scroll offset without error.
    scene.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, {"pos": scene.log_panel_rect.center})
    )
    scene.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": 2}))
    scene.render(headless_display)


def test_game_app_headless_loop_smoke() -> None:
    app = GameApp(
        data_dir=DATA_DIR,
        assets_dir=PROJECT_ROOT / "assets",
        window_size=(1280, 720),
        rng=random.Random(7),
    )
    app.run(max_frames=3)


def test_core_and_data_loader_have_zero_pygame_imports() -> None:
    src_root = PROJECT_ROOT / "src" / "dnd2d"
    for package_name in ("core", "data_loader"):
        for py_file in (src_root / package_name).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not alias.name.startswith("pygame"), f"pygame import in {py_file}"
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    assert not module.startswith("pygame"), f"pygame import in {py_file}"
