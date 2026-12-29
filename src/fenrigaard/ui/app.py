"""Main pygame-ce application host and scene manager."""

from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Protocol

import pygame

from fenrigaard.core.events import JourneyState
from fenrigaard.core.exploration import ExplorationState
from fenrigaard.core.models import CombatOutcome, Combatant, CombatState, GameData
from fenrigaard.core.party import CampaignState, create_campaign
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_map
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_scene import CombatScene
from fenrigaard.ui.event_scene import EventScene
from fenrigaard.ui.exploration_scene import ExplorationScene
from fenrigaard.ui.scene_art import SceneArtProvider
from fenrigaard.ui.tavern_scene import TavernScene

_DEFAULT_WINDOW_SIZE: tuple[int, int] = (1280, 720)
_TARGET_FPS: int = 60
_MAX_DT: float = 0.1
_TEST_MAP_ID: str = "test_grounds"


class _Scene(Protocol):
    """Minimal protocol implemented by all playable pygame-ce scenes."""

    def handle_event(self, event: pygame.event.Event) -> None: ...
    def update(self, dt: float) -> None: ...
    def render(self, surface: pygame.Surface) -> None: ...


def resolve_project_root() -> Path:
    """Resolve the repository root directory containing `data/`."""
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / "data").is_dir():
        return candidate
    cwd = Path.cwd()
    if (cwd / "data").is_dir():
        return cwd
    return candidate


class GameApp:
    """Host the pygame-ce display, clock, and scene transitions."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        assets_dir: Path | None = None,
        window_size: tuple[int, int] = _DEFAULT_WINDOW_SIZE,
        rng: random.Random | None = None,
    ) -> None:
        root = resolve_project_root()
        self.data_dir = Path(data_dir) if data_dir is not None else root / "data"
        self.assets_dir = Path(assets_dir) if assets_dir is not None else root / "assets"
        self.window_size = window_size
        self.rng = rng

        self.game_data: GameData | None = None
        self.assets: AssetProvider | None = None
        self.scene_art: SceneArtProvider | None = None
        self.campaign: CampaignState | None = None
        self.journey: JourneyState | None = None
        self.active_scene: _Scene | None = None

    def _open_char_creation(self) -> None:
        assert self.game_data is not None and self.assets is not None
        self.campaign = None
        self.journey = None
        self.active_scene = CharCreationScene(
            self.game_data,
            self.assets,
            on_character_created=self._on_character_created,
            rng=self.rng,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("Fenrigaard — Character Creation")

    def _on_character_created(self, hero: Combatant) -> None:
        assert self.game_data is not None
        self.campaign = create_campaign(hero, self.game_data)
        self._open_tavern()

    def _open_tavern(self) -> None:
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        self.journey = None
        self.active_scene = TavernScene(
            self.campaign,
            self.game_data,
            self.assets,
            on_embark=self._on_embark_journey,
            on_quick_skirmish=self._on_quick_skirmish,
            on_new_hero=self._open_char_creation,
            on_explore=self._open_test_map,
            scene_art=self.scene_art,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("Fenrigaard — The Hearthstone Tavern")

    def _open_test_map(self) -> None:
        """Temporary entry to the development map; the map is reloaded on each visit."""
        assert self.assets is not None and self.campaign is not None
        try:
            map_data = load_map(self.data_dir, _TEST_MAP_ID)
            state = ExplorationState(map_data)
        except ValueError as exc:
            print(f"Cannot open map '{_TEST_MAP_ID}': {exc}", file=sys.stderr)
            if isinstance(self.active_scene, TavernScene):
                self.active_scene.set_status(f"Cannot open the map: {exc}", (224, 86, 86), 8.0)
            return
        self.active_scene = ExplorationScene(
            state,
            map_data,
            self.campaign,
            self.assets,
            CharacterSprites(self.assets_dir),
            on_leave=self._open_tavern,
            screen_size=self.window_size,
        )
        pygame.display.set_caption(f"Fenrigaard — {map_data.name}")

    def _on_embark_journey(self) -> None:
        assert self.game_data is not None and self.campaign is not None
        self.journey = JourneyState.start_journey(self.game_data)
        self._open_event_scene()

    def _open_event_scene(self) -> None:
        assert (
            self.game_data is not None
            and self.assets is not None
            and self.scene_art is not None
            and self.campaign is not None
            and self.journey is not None
        )
        self.active_scene = EventScene(
            self.journey,
            self.campaign,
            self.game_data,
            self.assets,
            self.scene_art,
            on_trigger_combat=self._on_event_trigger_combat,
            on_return_to_tavern=self._open_tavern,
            rng=self.rng,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("Fenrigaard — Whispering Forest Journey")

    def _on_event_trigger_combat(self, pool_id: str) -> None:
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        combat_party = self.campaign.prepare_combat_party()
        self.active_scene = CombatScene(
            self.game_data,
            self.assets,
            rng=self.rng,
            screen_size=self.window_size,
            party=combat_party,
            encounter_pool_id=pool_id,
            return_button_label="Continue Journey",
            on_return_to_tavern=self._on_journey_combat_return,
        )
        pygame.display.set_caption("Fenrigaard — Forest Encounter")

    def _on_journey_combat_return(self, combat_state: CombatState) -> None:
        assert self.campaign is not None and self.game_data is not None
        self.campaign.apply_combat_results(combat_state)
        if combat_state.outcome is CombatOutcome.VICTORY and self.journey is not None:
            self.journey.resolve_combat_return(combat_state, self.game_data)
            self._open_event_scene()
            return
        self._open_tavern()

    def _on_quick_skirmish(self) -> None:
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        combat_party = self.campaign.prepare_combat_party()
        self.active_scene = CombatScene(
            self.game_data,
            self.assets,
            rng=self.rng,
            screen_size=self.window_size,
            party=combat_party,
            return_button_label="Return to Tavern",
            on_return_to_tavern=self._on_return_to_tavern,
        )
        pygame.display.set_caption("Fenrigaard — Combat Arena")

    def _on_return_to_tavern(self, combat_state: CombatState) -> None:
        assert self.campaign is not None
        self.campaign.apply_combat_results(combat_state)
        self._open_tavern()

    def run(self, *, max_frames: int | None = None) -> None:
        """Initialize pygame-ce and run the active scene loop until quit."""
        pygame.init()
        try:
            screen = pygame.display.set_mode(self.window_size)
            clock = pygame.time.Clock()

            self.game_data = load_game_data(self.data_dir)
            self.assets = AssetProvider(self.assets_dir)
            self.scene_art = SceneArtProvider(self.assets_dir)
            self._open_char_creation()

            running = True
            frames = 0
            while running:
                dt = min(clock.tick(_TARGET_FPS) / 1000.0, _MAX_DT)

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                        break
                    if (
                        event.type == pygame.KEYDOWN
                        and event.key == pygame.K_ESCAPE
                        and not getattr(self.active_scene, "handles_escape", False)
                    ):
                        running = False
                        break
                    if self.active_scene is not None:
                        self.active_scene.handle_event(event)

                if not running or self.active_scene is None:
                    break

                self.active_scene.update(dt)
                self.active_scene.render(screen)
                pygame.display.flip()

                frames += 1
                if max_frames is not None and frames >= max_frames:
                    running = False
        finally:
            pygame.quit()
