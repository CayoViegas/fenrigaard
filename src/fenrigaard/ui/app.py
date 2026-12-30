"""Main pygame-ce application host and scene manager."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Protocol

import pygame

from fenrigaard.core.maps import MapData
from fenrigaard.core.models import CombatOutcome, Combatant, CombatState, GameData
from fenrigaard.core.party import CampaignState, create_campaign
from fenrigaard.core.world import WorldState
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.char_creation_scene import CharCreationScene
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_scene import CombatScene
from fenrigaard.ui.game_over_scene import GameOverScene
from fenrigaard.ui.scene_art import SceneArtProvider
from fenrigaard.ui.world_scene import WorldScene

_DEFAULT_WINDOW_SIZE: tuple[int, int] = (1280, 720)
_TARGET_FPS: int = 60
_MAX_DT: float = 0.1
_START_MAP_ID: str = "tavern"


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
        self.maps: dict[str, MapData] = {}
        self.assets: AssetProvider | None = None
        self.sprites: CharacterSprites | None = None
        self.scene_art: SceneArtProvider | None = None
        self.campaign: CampaignState | None = None
        self.world_scene: WorldScene | None = None
        self.active_scene: _Scene | None = None
        self.quit_requested = False

    def load_content(self) -> None:
        """Load data, maps, and art providers; a display must already be open."""
        self.game_data = load_game_data(self.data_dir)
        self.maps = load_maps(self.data_dir, self.game_data.events)
        self.assets = AssetProvider(self.assets_dir)
        self.sprites = CharacterSprites(self.assets_dir)
        self.scene_art = SceneArtProvider(self.assets_dir)

    def _open_char_creation(self) -> None:
        assert self.game_data is not None and self.assets is not None
        self.campaign = None
        self.world_scene = None
        self.active_scene = CharCreationScene(
            self.game_data,
            self.assets,
            on_character_created=self._on_character_created,
            rng=self.rng,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("Fenrigaard — Character Creation")

    def _on_character_created(self, hero: Combatant) -> None:
        """Start a fresh campaign and world with the party standing in the tavern."""
        assert self.game_data is not None and self.assets is not None
        assert self.sprites is not None and self.scene_art is not None
        self.campaign = create_campaign(hero, self.game_data)
        self.world_scene = WorldScene(
            self.campaign,
            WorldState(self.maps, _START_MAP_ID),
            self.game_data,
            self.assets,
            self.sprites,
            self.scene_art,
            on_combat=self._start_combat,
            on_new_hero=self._open_char_creation,
            on_quit=self._request_quit,
            rng=self.rng,
            screen_size=self.window_size,
        )
        self.active_scene = self.world_scene

    def _start_combat(self, pool_id: str | None) -> None:
        """Open a campaign fight; without a pool it is a random training skirmish."""
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        self.active_scene = CombatScene(
            self.game_data,
            self.assets,
            rng=self.rng,
            screen_size=self.window_size,
            party=self.campaign.prepare_combat_party(),
            encounter_pool_id=pool_id,
            return_button_label="Continue",
            on_return_to_tavern=self._on_combat_return,
            allow_restart=False,
        )
        pygame.display.set_caption("Fenrigaard — Combat")

    def _on_combat_return(self, combat_state: CombatState) -> None:
        if combat_state.outcome is CombatOutcome.DEFEAT:
            self._open_game_over()
            return
        assert self.world_scene is not None
        self.active_scene = self.world_scene
        self.world_scene.after_combat(combat_state)

    def _open_game_over(self) -> None:
        self.campaign = None
        self.world_scene = None
        self.active_scene = GameOverScene(
            on_continue=self._open_char_creation, screen_size=self.window_size
        )
        pygame.display.set_caption("Fenrigaard — Game Over")

    def _request_quit(self) -> None:
        self.quit_requested = True

    def run(self, *, max_frames: int | None = None) -> None:
        """Initialize pygame-ce and run the active scene loop until quit."""
        pygame.init()
        try:
            screen = pygame.display.set_mode(self.window_size)
            clock = pygame.time.Clock()

            self.load_content()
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
                    if self.quit_requested:
                        running = False
                        break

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
