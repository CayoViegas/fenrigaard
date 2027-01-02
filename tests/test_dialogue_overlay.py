"""Headless smoke tests for the portrait dialogue overlay."""

from __future__ import annotations

import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from fenrigaard.core.combat import build_starter_party
from fenrigaard.core.events import EventSession
from fenrigaard.core.models import CombatOutcome, CombatState
from fenrigaard.core.party import create_campaign
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.ui.app import resolve_project_root
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.dialogue_overlay import DialogueOverlay, portrait_id_for
from fenrigaard.ui.menus import JourneySummary
from fenrigaard.ui.scene_art import SceneArtProvider

PROJECT_ROOT = resolve_project_root()


@pytest.fixture
def screen() -> pygame.Surface:
    pygame.init()
    yield pygame.display.set_mode((1280, 720))
    pygame.quit()


class _Harness:
    def __init__(self, screen: pygame.Surface, seed: int = 1) -> None:
        self.screen = screen
        self.data = load_game_data(PROJECT_ROOT / "data")
        hero = next(m for m in build_starter_party(self.data) if m.class_id == "fighter")
        self.campaign = create_campaign(hero, self.data)
        self.combats: list[str] = []
        self.completed: list[str] = []
        self.overlay = DialogueOverlay(
            self.campaign,
            self.data,
            AssetProvider(PROJECT_ROOT / "assets"),
            SceneArtProvider(PROJECT_ROOT / "assets"),
            on_combat=self.combats.append,
            on_complete=self.completed.append,
            rng=random.Random(seed),
        )

    def open(self, event_id: str, node_id: str | None = None) -> None:
        self.overlay.open_event(EventSession.start(self.data, event_id, node_id))
        self.overlay.render(self.screen)

    def key(self, key: int) -> bool:
        consumed = self.overlay.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key}))
        self.overlay.render(self.screen)
        return consumed

    def click(self, pos: tuple[int, int]) -> None:
        self.overlay.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": pos})
        )
        self.overlay.render(self.screen)

    def read_on(self) -> None:
        """Dismiss dice and text pages until choices appear or the dialogue closes."""
        for _ in range(30):
            if not self.overlay.is_open or self.overlay.visible_choices():
                return
            self.key(pygame.K_SPACE)
        raise AssertionError("dialogue did not progress")

    def pick(self, choice_id: str) -> None:
        self.click(self.overlay.choice_rects[choice_id].center)

    def combat_result(self, outcome: CombatOutcome, surrendered: str | None = None) -> None:
        state = CombatState(combatants={}, turn_order=[])
        state.outcome = outcome
        state.surrendered_enemy_id = surrendered
        self.overlay.resume_after_combat(state)


def test_portrait_id_is_derived_from_the_speaker_name() -> None:
    assert portrait_id_for("Innkeeper Martha") == "innkeeper_martha"


def test_portrait_uses_the_png_when_present_and_a_placeholder_otherwise(
    screen: pygame.Surface, tmp_path: Path
) -> None:
    (tmp_path / "portraits").mkdir()
    art = pygame.Surface((32, 32))
    art.fill((12, 234, 56))
    pygame.image.save(art, str(tmp_path / "portraits" / "martha.png"))
    provider = AssetProvider(tmp_path)

    assert provider.get_portrait("martha").get_at((128, 128))[:3] == (12, 234, 56)
    assert provider.get_portrait("nobody").get_size() == (256, 256)


def test_check_shows_dice_then_outcome_and_completes_the_event(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("tavern_rumors")

    game.key(pygame.K_1)
    assert game.overlay.dice_showcase.is_active
    game.read_on()
    game.pick("set_out")
    game.read_on()

    assert game.completed == ["tavern_rumors"]
    assert not game.overlay.is_open


def test_outcome_text_is_hidden_while_the_die_is_on_screen(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("tavern_rumors")
    node_pages = game.overlay.pages()

    game.key(pygame.K_1)
    assert game.overlay.pages() == node_pages

    game.key(pygame.K_SPACE)  # reveal the roll
    game.key(pygame.K_SPACE)  # dismiss it
    assert game.overlay.pages() != node_pages


def test_damage_from_a_check_is_not_shown_until_the_die_settles(
    screen: pygame.Surface,
) -> None:
    game = _Harness(screen, seed=_failing_seed())
    game.open("wayside_shrine")
    actor = game.campaign.player
    before = actor.hp

    game.pick("disarm_snare")

    assert actor.hp < before  # the rules apply the damage at once
    assert game.overlay.dice_showcase.is_rolling_phase
    assert game.overlay.displayed_hp(actor) == before

    game.key(pygame.K_SPACE)  # reveal the roll

    assert game.overlay.dice_showcase.is_impact_ready
    assert game.overlay.displayed_hp(actor) == actor.hp


def _failing_seed() -> int:
    """A seed whose first d20 is low enough to fail any check in the test."""
    return next(seed for seed in range(100) if random.Random(seed).randint(1, 20) <= 3)


def test_the_clicked_party_member_makes_the_roll(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("tavern_rumors")
    wizard = next(m for m in game.campaign.active_party if m.class_id == "wizard")

    game.click(game.overlay.card_rects[wizard.id].center)
    game.pick("study_survey_map")

    assert game.overlay.dice_showcase.entry.actor_name == wizard.name


def test_every_choice_fits_between_the_party_cards_and_the_text_box(
    screen: pygame.Surface,
) -> None:
    game = _Harness(screen)
    game.campaign.story_flags.update({"spared_goblin_scout", "captured_goblin_intel"})
    game.open("cavern_gate")

    rects = list(game.overlay.choice_rects.values())
    cards_bottom = max(r.bottom for r in game.overlay.card_rects.values())
    assert len(rects) >= 4
    assert all(r.top > cards_bottom and r.bottom < game.overlay.text_box_rect.top for r in rects)
    assert rects[0].collidelist(rects[1:]) == -1


def test_escape_never_abandons_an_event_but_closes_a_message(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("tavern_rumors")
    assert game.key(pygame.K_ESCAPE) is False
    assert game.overlay.is_open

    game.overlay.close()
    game.overlay.show_message(None, "The door is stuck.")
    assert game.key(pygame.K_ESCAPE) is True
    assert not game.overlay.is_open


def test_long_message_is_paged_before_it_closes(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.overlay.show_message("Innkeeper Martha", "A very long rumor indeed. " * 40)
    game.overlay.render(screen)
    pages = len(game.overlay.pages())

    assert pages > 1
    for _ in range(pages - 1):
        game.key(pygame.K_SPACE)
        assert game.overlay.is_open
    game.click(game.overlay.continue_rect.center)
    assert not game.overlay.is_open


@pytest.mark.parametrize(
    ("surrendered", "node_id"),
    [(None, "crossroads_victory"), ("goblin", "crossroads_surrender")],
)
def test_combat_waits_and_returns_to_the_matching_node(
    screen: pygame.Surface, surrendered: str | None, node_id: str
) -> None:
    game = _Harness(screen)
    game.open("forest_crossroads")
    game.pick("charge_ambush")
    assert game.combats == []  # outcome text is read before the fight starts
    game.key(pygame.K_SPACE)

    assert game.combats == ["goblin_ambush"]
    assert game.overlay.is_waiting_combat and not game.overlay.is_open
    game.combat_result(CombatOutcome.VICTORY, surrendered)
    game.overlay.render(screen)

    assert game.overlay.session.node_id == node_id


def test_defeat_closes_without_completing(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("forest_crossroads")
    game.pick("charge_ambush")
    game.key(pygame.K_SPACE)

    game.combat_result(CombatOutcome.DEFEAT)

    assert not game.overlay.is_open and game.overlay.event_id is None
    assert game.completed == []


def test_backdrop_flag_changes_what_is_drawn_behind(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    colors = []
    for event_id in ("tavern_rumors", "cavern_gate"):
        screen.fill((0, 0, 0))
        game.overlay.close()
        game.open(event_id)
        colors.append(screen.get_at((1270, 20))[:3])

    assert sum(colors[1]) > sum(colors[0])


def test_mouse_snaps_the_die_then_only_continue_dismisses_it(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.open("tavern_rumors")
    game.pick("press_merchant")
    dice = game.overlay.dice_showcase
    assert dice.is_rolling_phase

    game.click((640, 360))  # anywhere: snap to the result
    assert dice.is_waiting_continue

    game.click((10, 10))  # outside the button: the result stays
    assert dice.is_active

    game.click(dice.continue_button_rect.center)
    assert not dice.is_active and game.overlay.is_open


@pytest.mark.parametrize(("flags", "offered"), [(set(), True), ({"died_merchant"}, False)])
def test_a_dead_merchant_is_not_offered_for_recruiting(
    screen: pygame.Surface, flags: set[str], offered: bool
) -> None:
    game = _Harness(screen)
    game.campaign.story_flags.update(flags)
    game.open("tavern_rumors", "tavern_prepared")
    game.read_on()

    ids = [item.choice.id for item in game.overlay.visible_choices()]

    assert ("recruit_merchant" in ids) is offered
    assert "set_out" in ids


def test_journey_summary_leaves_death_flags_out(screen: pygame.Surface) -> None:
    game = _Harness(screen)
    game.campaign.story_flags.update({"died_merchant", "knows_ambush_spot"})

    summary = JourneySummary(game.campaign, screen.get_size())

    assert summary.intel_lines() == ["Knows Ambush Spot"]
