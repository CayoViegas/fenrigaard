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

from fenrigaard.core.combat import build_starter_party, perform_action, start_combat
from fenrigaard.core.events import JourneyState
from fenrigaard.core.exploration import ExplorationState
from fenrigaard.core.models import CombatOutcome, Combatant, CombatState
from fenrigaard.core.party import MAX_PARTY_SIZE, create_campaign
from fenrigaard.core.rules import Ability
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_map
from fenrigaard.ui.app import GameApp, resolve_project_root
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_scene import CombatScene
from fenrigaard.ui.event_scene import EventScene
from fenrigaard.ui.exploration_scene import STEP_DURATION, ExplorationScene
from fenrigaard.ui.scene_art import SceneArtProvider
from fenrigaard.ui.tavern_scene import TavernScene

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


def test_event_scene_direct_choice_skill_check_surrender_routing_and_journey_completion(
    headless_display: pygame.Surface,
) -> None:
    data = load_game_data(DATA_DIR)
    assets = AssetProvider(PROJECT_ROOT / "assets")
    scene_art = SceneArtProvider(PROJECT_ROOT / "assets")

    party = build_starter_party(data)
    campaign = create_campaign(party[0], data)
    for _ in range(3):
        campaign.recruit_companion(campaign.tavern_companions[0].id)
    assert campaign.can_embark()

    journey = JourneyState.start_journey(data)
    triggered_pools: list[str] = []
    returned_to_tavern: list[bool] = []

    event_scene = EventScene(
        journey,
        campaign,
        data,
        assets,
        scene_art,
        on_trigger_combat=triggered_pools.append,
        on_return_to_tavern=lambda: returned_to_tavern.append(True),
        rng=random.Random(17),
        screen_size=headless_display.get_size(),
        roll_duration=0.2,
    )
    event_scene.render(headless_display)

    # Select second party member as roller via click
    second_member_id = campaign.active_party[1].id
    event_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": event_scene.party_card_rects[second_member_id].center},
        )
    )
    assert event_scene.selected_actor_id == second_member_id

    # Stage 1: Trigger a skill-check choice ('press_merchant') -> BG3 dice showcase
    press_rect = event_scene.choice_button_rects["press_merchant"]
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": press_rect.center})
    )
    assert event_scene.dice_showcase.is_active
    assert event_scene.dice_showcase.is_rolling_phase
    event_scene.update(0.05)
    event_scene.render(headless_display)

    # Click during rolling snaps to result; showcase holds until Continue is clicked
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (640, 360)})
    )
    assert event_scene.dice_showcase.is_active
    assert event_scene.dice_showcase.is_waiting_continue
    event_scene.render(headless_display)

    for _ in range(10):
        event_scene.update(0.1)
    assert event_scene.dice_showcase.is_active

    # Click Continue button -> advances to terminal node 'tavern_prepared'
    continue_rect = event_scene.dice_showcase.continue_button_rect
    assert continue_rect.width > 0
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": continue_rect.center})
    )
    assert not event_scene.dice_showcase.is_active
    assert journey.current_node_id == "tavern_prepared"
    event_scene.render(headless_display)

    # Click Continue Journey on terminal node -> advances to Stage 2 ('forest_crossroads')
    assert event_scene.continue_stage_button_rect.width > 0
    event_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": event_scene.continue_stage_button_rect.center},
        )
    )
    assert journey.stage_index == 1
    assert journey.current_node_id == "crossroads_start"
    event_scene.render(headless_display)

    # Stage 2: Trigger combat directly via 'charge_ambush'
    charge_rect = event_scene.choice_button_rects["charge_ambush"]
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": charge_rect.center})
    )
    assert triggered_pools == ["goblin_ambush"]
    assert journey.pending_surrender_node_id == "crossroads_surrender"

    # Launch CombatScene with goblin_ambush pool and verify surrender wiring + visuals
    combat_scene = CombatScene(
        data,
        assets,
        rng=random.Random(5),
        screen_size=headless_display.get_size(),
        party=campaign.prepare_combat_party(),
        encounter_pool_id="goblin_ambush",
        return_button_label="Continue Journey",
        on_return_to_tavern=lambda _state: None,
    )
    assert combat_scene.state.surrender_enemy_id == "goblin"
    combat_scene.render(headless_display)

    # Construct a deterministic last-standing goblin surrender in CombatScene to verify UI
    goblin_template = data.enemies["goblin"]
    solo_goblin = Combatant(
        id="enemy_1",
        name="Goblin",
        team="enemy",
        sprite_id=goblin_template.sprite_id,
        max_hp=goblin_template.max_hp,
        hp=1,
        ac=goblin_template.ac,
        abilities=goblin_template.abilities,
        action_ids=goblin_template.action_ids,
        attack_bonus=goblin_template.attack_bonus,
        template_id="goblin",
    )
    surrender_party = build_starter_party(data)
    combat_scene.state = start_combat(
        surrender_party,
        [solo_goblin],
        data,
        random.Random(1),
        surrender_enemy_id="goblin",
    )
    # Force wizard's auto-hit Magic Missile to trigger guaranteed last-standing surrender
    wizard_id = next(c.id for c in surrender_party if c.class_id == "wizard")
    combat_scene.state.current_turn_index = combat_scene.state.turn_order.index(wizard_id)
    events = perform_action(combat_scene.state, "magic_missile", "enemy_1", data, random.Random(1))
    assert combat_scene.state.surrendered_enemy_id == "enemy_1"
    assert combat_scene.state.outcome is CombatOutcome.VICTORY
    assert any(ev.event_type == "enemy_surrender" for ev in events)

    combat_scene.dice_showcase.start(
        events,
        actor_name="Lyra",
        target_name="Goblin",
        action_name="Magic Missile",
        target_ac=solo_goblin.ac,
    )
    combat_scene.dice_showcase.advance()
    combat_scene.render(headless_display)
    combat_scene.dice_showcase.advance()
    combat_scene.render(headless_display)

    # Route surrendered combat victory back into JourneyState -> interrogation node!
    journey.resolve_combat_return(combat_scene.state, data)
    assert journey.current_node_id == "crossroads_surrender"
    event_scene.render(headless_display)

    # Choose direct mercy choice -> sets 'spared_goblin_scout' flag
    spare_rect = event_scene.choice_button_rects["spare_and_release"]
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": spare_rect.center})
    )
    assert "spared_goblin_scout" in campaign.story_flags
    assert journey.current_node_id == "crossroads_parley"
    event_scene.render(headless_display)

    # Advance to Stage 3 ('wayside_shrine') via Space key
    event_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
    assert journey.stage_index == 2
    assert journey.current_node_id == "shrine_start"
    event_scene.render(headless_display)

    # Stage 3: Skirt shrine -> advance to Stage 4 ('cavern_gate')
    skirt_rect = event_scene.choice_button_rects["skirt_shrine"]
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": skirt_rect.center})
    )
    event_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
    assert journey.stage_index == 3
    assert journey.current_node_id == "gate_start"
    event_scene.render(headless_display)

    # Stage 4: Watchword choice unlocked by 'spared_goblin_scout' flag!
    assert "use_scout_password" in event_scene.choice_button_rects
    pw_rect = event_scene.choice_button_rects["use_scout_password"]
    event_scene.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": pw_rect.center})
    )
    assert journey.current_node_id == "gate_entered_peaceful"
    event_scene.render(headless_display)

    # Complete Journey -> Cavern Gate Reached! summary overlay -> Return to Tavern
    event_scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
    assert journey.is_complete
    event_scene.render(headless_display)
    assert event_scene.summary_return_button_rect.width > 0

    event_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": event_scene.summary_return_button_rect.center},
        )
    )
    assert returned_to_tavern == [True]


def test_game_app_journey_and_tavern_routing_smoke(
    headless_display: pygame.Surface,
) -> None:
    app = GameApp(
        data_dir=DATA_DIR,
        assets_dir=PROJECT_ROOT / "assets",
        window_size=headless_display.get_size(),
        rng=random.Random(11),
    )
    app.game_data = load_game_data(DATA_DIR)
    app.assets = AssetProvider(PROJECT_ROOT / "assets")
    app.scene_art = SceneArtProvider(PROJECT_ROOT / "assets")
    app._open_char_creation()
    assert isinstance(app.active_scene, CharCreationScene)

    # Create hero -> TavernScene with both Embark on Journey and Quick Skirmish
    party = build_starter_party(app.game_data)
    app._on_character_created(party[0])
    assert isinstance(app.active_scene, TavernScene)
    assert app.campaign is not None
    tavern = app.active_scene
    tavern.render(headless_display)
    assert tavern.quick_skirmish_button_rect.width > 0

    # Fill party to 4/4 and launch Journey -> EventScene
    for _ in range(3):
        app.campaign.recruit_companion(app.campaign.tavern_companions[0].id)
    tavern.render(headless_display)
    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": tavern.embark_button_rect.center},
        )
    )
    assert isinstance(app.active_scene, EventScene)
    app.active_scene.render(headless_display)

    # Trigger combat from EventScene -> CombatScene with Continue Journey label
    app._on_event_trigger_combat("goblin_ambush")
    assert isinstance(app.active_scene, CombatScene)
    assert app.active_scene.return_button_label == "Continue Journey"
    assert app.active_scene.state.surrender_enemy_id == "goblin"

    # Defeat returns safely to TavernScene
    app.active_scene.state.outcome = CombatOutcome.DEFEAT
    app._on_journey_combat_return(app.active_scene.state)
    assert isinstance(app.active_scene, TavernScene)

    # Quick Skirmish button launches CombatScene with Return to Tavern label
    app.active_scene.render(headless_display)
    app.active_scene.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": app.active_scene.quick_skirmish_button_rect.center},
        )
    )
    assert isinstance(app.active_scene, CombatScene)
    assert app.active_scene.return_button_label == "Return to Tavern"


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


def _exploration_scene(left: list[bool] | None = None) -> ExplorationScene:
    data = load_game_data(DATA_DIR)
    map_data = load_map(DATA_DIR, "test_grounds")
    return ExplorationScene(
        ExplorationState(map_data),
        map_data,
        create_campaign(build_starter_party(data)[0], data),
        AssetProvider(PROJECT_ROOT / "assets"),
        CharacterSprites(PROJECT_ROOT / "assets"),
        on_leave=lambda: left.append(True) if left is not None else None,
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


def test_exploration_trigger_message_stops_movement_until_closed(
    headless_display: pygame.Surface,
) -> None:
    left: list[bool] = []
    scene = _exploration_scene(left)

    _key(scene, pygame.K_d)
    _run(scene, 3.0)
    assert scene.state.leader_position == (12, 8)
    assert scene.message is not None and scene.message.source_id == "doorway"
    scene.render(headless_display)

    _key(scene, pygame.K_ESCAPE)
    assert scene.message is None and not left
    _run(scene, 0.5)
    assert scene.state.leader_position == (12, 8)

    _key(scene, pygame.K_ESCAPE)
    assert left == [True]


def test_exploration_clicking_an_npc_walks_up_and_talks(
    headless_display: pygame.Surface,
) -> None:
    scene = _exploration_scene()
    for goal in ((12, 9), (20, 9)):
        scene.state.fired_triggers.update(("doorway", "doorway_side"))
        while scene.state.leader_position != goal:
            assert scene.state.try_step(scene.state.path_to(goal)[0]).moved
    scene = ExplorationScene(
        scene.state,
        load_map(DATA_DIR, "test_grounds"),
        scene.campaign,
        scene.assets,
        scene.sprites,
        on_leave=lambda: None,
    )
    guard = scene.state.npc_positions["patrol_guard"]
    # The scene was rebuilt mid-patrol, so sync the guard it draws before clicking it.
    scene._npcs["patrol_guard"].begin_step(guard, guard, STEP_DURATION)
    scene.render(headless_display)

    _click(scene, guard)
    _run(scene, 8.0)

    assert scene.message is not None and scene.message.speaker == "Patrolling Guard"
    scene.render(headless_display)
    _key(scene, pygame.K_SPACE)
    assert scene.message is None
    _key(scene, pygame.K_e)
    assert scene.message is not None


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


def test_game_app_test_map_entry_return_and_broken_map(
    headless_display: pygame.Surface,
    tmp_path: Path,
) -> None:
    app = GameApp(data_dir=DATA_DIR, assets_dir=PROJECT_ROOT / "assets")
    app.game_data = load_game_data(DATA_DIR)
    app.assets = AssetProvider(PROJECT_ROOT / "assets")
    app.scene_art = SceneArtProvider(PROJECT_ROOT / "assets")
    app._on_character_created(build_starter_party(app.game_data)[0])
    tavern = app.active_scene
    assert isinstance(tavern, TavernScene)
    tavern.render(headless_display)

    tavern.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": tavern.explore_button_rect.center}
        )
    )
    assert isinstance(app.active_scene, ExplorationScene)
    assert pygame.display.get_caption()[0] == "Fenrigaard — Test Grounds"
    app.active_scene.render(headless_display)
    _key(app.active_scene, pygame.K_ESCAPE)
    assert isinstance(app.active_scene, TavernScene)

    app.data_dir = tmp_path
    tavern = app.active_scene
    app._open_test_map()
    assert app.active_scene is tavern
    assert "Cannot open the map" in tavern.status_message


def test_game_app_escape_reaches_exploration_but_still_quits_elsewhere(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escape = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE})
    app = GameApp(data_dir=DATA_DIR, assets_dir=PROJECT_ROOT / "assets")
    seen: list[str] = []
    frames = iter(range(10))

    def fake_get() -> list[pygame.event.Event]:
        frame = next(frames)
        if frame == 0:
            app._on_character_created(build_starter_party(app.game_data)[0])
            app._open_test_map()
        seen.append(type(app.active_scene).__name__)
        return [escape]

    monkeypatch.setattr(pygame.event, "get", fake_get)
    app.run(max_frames=10)

    # First Escape leaves the map; the second, in the tavern, quits.
    assert seen == ["ExplorationScene", "TavernScene"]
