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

from dnd2d.core.models import CombatOutcome, Combatant, CombatState
from dnd2d.core.party import MAX_PARTY_SIZE, create_campaign
from dnd2d.core.rules import Ability
from dnd2d.data_loader.loader import load_game_data
from dnd2d.ui.app import GameApp, resolve_project_root
from dnd2d.ui.assets import AssetProvider
from dnd2d.ui.char_creation_scene import CharCreationScene
from dnd2d.ui.combat_scene import CombatScene
from dnd2d.ui.tavern_scene import TavernScene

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


def test_end_to_end_char_creation_tavern_and_combat_flow(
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
            {"button": 1, "pos": char_scene.class_button_rects["paladin"].center},
        )
    )
    assert char_scene.selected_race_id == "hill_dwarf"
    assert char_scene.selected_class_id == "paladin"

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
    assert hero.class_id == "paladin"
    assert hero.race_id == "hill_dwarf"

    # Transition to TavernScene
    campaign = create_campaign(hero, data)
    assert len(campaign.active_party) == 1
    assert len(campaign.tavern_companions) == 11

    embark_count = 0
    new_hero_count = 0

    def _on_embark() -> None:
        nonlocal embark_count
        embark_count += 1

    def _on_new_hero() -> None:
        nonlocal new_hero_count
        new_hero_count += 1

    tavern = TavernScene(
        campaign,
        data,
        assets,
        on_embark=_on_embark,
        on_new_hero=_on_new_hero,
        screen_size=headless_display.get_size(),
    )
    tavern.render(headless_display)

    # Embark is strictly blocked at 1/4
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.embark_button_rect.center},
        )
    )
    assert embark_count == 0
    assert not campaign.can_embark()

    # Scroll roster down and inspect a companion
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.roster_scroll_down_rect.center},
        )
    )
    assert tavern.roster_scroll_offset == 1
    first_visible_id = next(iter(tavern.roster_card_rects))
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.roster_card_rects[first_visible_id].center},
        )
    )
    assert tavern.inspected_id == first_visible_id
    tavern.render(headless_display)

    # Recruit 3 companions to reach 4/4
    for _ in range(3):
        comp_id, btn_rect = next(iter(tavern.recruit_button_rects.items()))
        tavern.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": btn_rect.center})
        )
        tavern.render(headless_display)

    assert len(campaign.active_party) == MAX_PARTY_SIZE
    assert campaign.can_embark()

    # Long Rest heals damaged party members and shows status feedback
    campaign.active_party[0].hp = 1
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.long_rest_button_rect.center},
        )
    )
    assert campaign.active_party[0].hp == campaign.active_party[0].max_hp
    assert "Long Rest" in tavern.status_message
    tavern.update(0.05)
    tavern.render(headless_display)

    # Embark now succeeds at 4/4
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.embark_button_rect.center},
        )
    )
    assert embark_count == 1

    # Launch CombatScene with the Tavern party and Return to Tavern callback
    returned_states: list[CombatState] = []
    combat_scene = CombatScene(
        data,
        assets,
        rng=random.Random(77),
        screen_size=headless_display.get_size(),
        enemy_turn_delay=0.1,
        party=campaign.prepare_combat_party(),
        on_return_to_tavern=returned_states.append,
    )
    combat_scene.render(headless_display)

    for _ in range(500):
        if (
            combat_scene.state.outcome is not CombatOutcome.ONGOING
            and not combat_scene.dice_showcase.is_active
        ):
            break
        if combat_scene.dice_showcase.is_active:
            combat_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
        elif combat_scene.is_player_turn:
            combat_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))
        else:
            combat_scene.update(0.1)
        combat_scene.render(headless_display)

    assert combat_scene.state.outcome in (CombatOutcome.VICTORY, CombatOutcome.DEFEAT)
    combat_scene.render(headless_display)
    assert combat_scene.return_tavern_button_rect.width > 0

    # Click Return to Tavern on the outcome banner
    combat_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": combat_scene.return_tavern_button_rect.center},
        )
    )
    assert len(returned_states) == 1

    campaign.apply_combat_results(returned_states[0])
    assert campaign.victories + campaign.defeats == 1
    assert all(member.hp >= 1 for member in campaign.active_party)
    tavern.render(headless_display)
    assert new_hero_count == 0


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
