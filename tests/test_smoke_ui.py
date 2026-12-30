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

from fenrigaard.core.combat import build_starter_party
from fenrigaard.core.exploration import ExplorationState
from fenrigaard.core.models import CombatOutcome, Combatant
from fenrigaard.core.party import MAX_PARTY_SIZE, create_campaign
from fenrigaard.core.rules import Ability
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.ui.app import GameApp, resolve_project_root
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_scene import CombatScene
from fenrigaard.ui.exploration_scene import STEP_DURATION, ExplorationScene
from fenrigaard.ui.scene_art import SceneArtProvider
from map_fixtures import load_fixture_map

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

    class_sprite_ids = [cls.sprite_id for cls in data.classes.values()]
    assert len(class_sprite_ids) == 12

    sprite_ids = [
        *class_sprite_ids,
        *(enemy.sprite_id for enemy in data.enemies.values()),
        "enemy_ancient_dragon",
    ]

    class_pixel_blobs: set[bytes] = set()
    for sprite_id in sprite_ids:
        surf = provider.get_sprite(sprite_id, (64, 64))
        assert isinstance(surf, pygame.Surface)
        assert surf.get_size() == (64, 64)
        # Cached instance returned on second lookup
        assert provider.get_sprite(sprite_id, (64, 64)) is surf
        if sprite_id in class_sprite_ids:
            class_pixel_blobs.add(pygame.image.tobytes(surf, "RGBA"))

    # All 12 classes render distinct geometric emblems
    assert len(class_pixel_blobs) == 12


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


def test_char_creation_flow_builds_a_party_of_four(
    headless_display: pygame.Surface,
) -> None:
    data = load_game_data(DATA_DIR)
    assets = AssetProvider(PROJECT_ROOT / "assets")
    rng = random.Random(123)

    created_heroes: list[Combatant] = []
    char_scene = CharCreationScene(
        data,
        assets,
        on_character_created=created_heroes.append,
        rng=rng,
        screen_size=headless_display.get_size(),
    )
    char_scene.render(headless_display)

    # Test Random Name button and keyboard typing in Hero Name box
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.random_name_button_rect.center},
        )
    )
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.name_input_rect.center},
        )
    )
    char_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_BACKSPACE}))
    char_scene.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a, "unicode": "a"})
    )
    char_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))

    # Select Hill Dwarf and Paladin
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.race_button_rects["hill_dwarf"].center},
        )
    )
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.class_button_rects["cleric"].center},
        )
    )
    assert char_scene.selected_race_id == "hill_dwarf"
    assert char_scene.selected_class_id == "cleric"

    # Point Buy + / - / Reset
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.ability_plus_rects[Ability.STR].center},
        )
    )
    assert char_scene.point_buy_scores.score(Ability.STR) == 9
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.reset_points_rect.center},
        )
    )
    assert char_scene.point_buy_scores.score(Ability.STR) == 8

    # Switch to Feeling Lucky (4d6), re-roll, and swap STR <-> CHA
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.lucky_mode_rect.center},
        )
    )
    assert char_scene.mode == "feeling_lucky"
    char_scene.render(headless_display)
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.reroll_button_rect.center},
        )
    )
    str_before = char_scene.lucky_scores[Ability.STR]
    cha_before = char_scene.lucky_scores[Ability.CHA]
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.ability_swap_rects[Ability.STR].center},
        )
    )
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.ability_swap_rects[Ability.CHA].center},
        )
    )
    assert char_scene.lucky_scores[Ability.STR] == cha_before
    assert char_scene.lucky_scores[Ability.CHA] == str_before

    # Switch back to Point Buy and spend some points, then Enter Tavern
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.point_buy_mode_rect.center},
        )
    )
    for _ in range(4):
        char_scene.handle_event(
            pygame.event.Event(
                pygame.MOUSEBUTTONDOWN,
                {"button": 1, "pos": char_scene.ability_plus_rects[Ability.STR].center},
            )
        )
    char_scene.update(0.05)
    char_scene.render(headless_display)
    char_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": char_scene.enter_tavern_button_rect.center},
        )
    )
    assert len(created_heroes) == 1
    hero = created_heroes[0]
    assert hero.class_id == "cleric"
    assert hero.race_id == "hill_dwarf"

    # The new campaign has the fixed party
    campaign = create_campaign(hero, data)
    assert len(campaign.active_party) == MAX_PARTY_SIZE
    assert set(char_scene.class_button_rects) == {"fighter", "rogue", "wizard", "cleric"}


def test_scene_art_provider_renders_all_scenes_fallback_and_disk_png(
    headless_display: pygame.Surface,
    tmp_path: Path,
) -> None:
    provider = SceneArtProvider(PROJECT_ROOT / "assets")
    banner_rect = pygame.Rect(0, 0, 640, 180)
    rendered_blobs: set[bytes] = set()

    for art_id in ("tavern_hearth", "forest_road", "forest_shrine", "cavern_gate", "unknown_ruin"):
        headless_display.fill((0, 0, 0))
        provider.render_scene(headless_display, art_id, banner_rect, elapsed=0.0)
        provider.render_scene(headless_display, art_id, banner_rect, elapsed=1.25)
        sub = headless_display.subsurface(banner_rect).copy()
        rendered_blobs.add(pygame.image.tobytes(sub, "RGBA"))

    # All 5 scene backdrops produce visually distinct illustrations
    assert len(rendered_blobs) == 5

    # Subtle backdrop mode renders cleanly
    provider.render_scene(headless_display, "tavern_hearth", banner_rect, elapsed=0.5, subtle=True)

    # Disk PNG override is loaded and scaled when present
    scenes_dir = tmp_path / "scenes"
    scenes_dir.mkdir(parents=True)
    custom = pygame.Surface((64, 32), pygame.SRCALPHA)
    custom.fill((21, 142, 210, 255))
    pygame.image.save(custom, str(scenes_dir / "custom_banner.png"))

    disk_provider = SceneArtProvider(tmp_path)
    headless_display.fill((0, 0, 0))
    disk_provider.render_scene(headless_display, "custom_banner", banner_rect, elapsed=0.0)
    pixel = headless_display.get_at((120, 60))
    assert (pixel.r, pixel.g, pixel.b) == (21, 142, 210)


def test_game_app_headless_loop_smoke() -> None:
    app = GameApp(
        data_dir=DATA_DIR,
        assets_dir=PROJECT_ROOT / "assets",
        window_size=(1280, 720),
        rng=random.Random(7),
    )
    app.run(max_frames=3)


def test_core_and_data_loader_have_zero_pygame_imports() -> None:
    src_root = PROJECT_ROOT / "src" / "fenrigaard"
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


def _exploration_scene(requests: list | None = None) -> ExplorationScene:
    data = load_game_data(DATA_DIR)
    map_data = load_fixture_map("test_grounds")
    return ExplorationScene(
        ExplorationState(map_data),
        map_data,
        create_campaign(build_starter_party(data)[0], data),
        AssetProvider(PROJECT_ROOT / "assets"),
        CharacterSprites(PROJECT_ROOT / "assets"),
        on_request=(requests if requests is not None else []).append,
    )


def _key(scene: ExplorationScene, key: int, *, up: bool = False) -> None:
    scene.handle_event(pygame.event.Event(pygame.KEYUP if up else pygame.KEYDOWN, {"key": key}))


def _click(scene: ExplorationScene, tile: tuple[int, int]) -> None:
    scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": scene.tile_screen_position(tile)}
        )
    )


def _run(scene: ExplorationScene, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        scene.update(1 / 60)


def test_exploration_held_keys_walk_without_pause_and_combine_into_diagonals(
    headless_display: pygame.Surface,
) -> None:
    scene = _exploration_scene()
    x, y = scene.state.leader_position

    _key(scene, pygame.K_d)
    _run(scene, STEP_DURATION * 3 + 0.05)
    _key(scene, pygame.K_d, up=True)
    assert scene.state.leader_position == (x + 4, y)
    assert scene.state.tick == 4
    scene.render(headless_display)

    _run(scene, 0.5)
    assert scene.state.tick == 4

    _key(scene, pygame.K_UP)
    _key(scene, pygame.K_LEFT)
    _run(scene, 0.05)
    _key(scene, pygame.K_UP, up=True)
    _key(scene, pygame.K_LEFT, up=True)
    assert scene.state.leader_position == (x + 3, y - 1)


def test_exploration_tap_takes_one_step(headless_display: pygame.Surface) -> None:
    scene = _exploration_scene()
    x, y = scene.state.leader_position

    _key(scene, pygame.K_s)
    _key(scene, pygame.K_s, up=True)
    _run(scene, 0.5)

    assert scene.state.leader_position == (x, y + 1)


def test_exploration_click_route_is_walked_and_cancelled_by_any_key(
    headless_display: pygame.Surface,
) -> None:
    scene = _exploration_scene()
    x, y = scene.state.leader_position

    _click(scene, (x + 3, y - 2))
    assert scene.route
    scene.render(headless_display)
    _run(scene, 1.0)
    assert scene.state.leader_position == (x + 3, y - 2)

    scene.render(headless_display)
    _click(scene, (x + 3, y + 3))
    _run(scene, 0.05)
    _key(scene, pygame.K_TAB)
    ticks = scene.state.tick
    _run(scene, 1.0)
    assert not scene.route
    assert scene.state.tick == ticks


def test_exploration_trigger_request_stops_movement_and_held_keys(
    headless_display: pygame.Surface,
) -> None:
    requests: list = []
    scene = _exploration_scene(requests)

    _key(scene, pygame.K_d)
    _run(scene, 3.0)

    assert scene.state.leader_position == (12, 8)
    assert [request.source_id for request in requests] == ["doorway"]
    scene.render(headless_display)


def test_exploration_clicking_an_npc_walks_up_and_talks(
    headless_display: pygame.Surface,
) -> None:
    requests: list = []
    scene = _exploration_scene(requests)
    for goal in ((12, 9), (20, 9)):
        scene.state.fired_triggers.update(("doorway", "doorway_side"))
        while scene.state.leader_position != goal:
            assert scene.state.try_step(scene.state.path_to(goal)[0]).moved
    # A scene built mid-patrol draws everyone where they are now.
    scene = ExplorationScene(
        scene.state,
        load_fixture_map("test_grounds"),
        scene.campaign,
        scene.assets,
        scene.sprites,
        on_request=requests.append,
    )
    guard = scene.state.npc_positions["patrol_guard"]
    scene.render(headless_display)

    _click(scene, guard)
    _run(scene, 8.0)

    assert [request.speaker for request in requests] == ["Patrolling Guard"]
    _key(scene, pygame.K_e)
    _run(scene, 0.1)
    assert len(requests) == 2


def test_exploration_layers_are_in_order_and_sheets_load_from_disk(
    headless_display: pygame.Surface,
    tmp_path: Path,
) -> None:
    scene = _exploration_scene()
    assert [layer.__name__ for layer in scene.layers] == [
        "_draw_ground",
        "_draw_ground_decals",
        "_draw_tactical_ui",
        "_draw_entities_and_props",
        "_draw_vfx",
        "_draw_lighting_and_fog",
    ]

    (tmp_path / "characters").mkdir()
    sheet = pygame.Surface((128, 192), pygame.SRCALPHA)
    sheet.fill((10, 200, 30, 255), (32, 96, 32, 48))
    pygame.image.save(sheet, str(tmp_path / "characters" / "guard.png"))
    sprites = CharacterSprites(tmp_path)

    assert sprites.frame("guard", "right", 1).get_at((5, 5))[:3] == (10, 200, 30)
    placeholders = {
        pygame.image.tobytes(sprites.frame("missing", facing, 0), "RGBA")
        for facing in ("down", "left", "right", "up")
    }
    assert len(placeholders) == 4
