"""Main pygame-ce application host and scene manager."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Protocol

import pygame

from dnd2d.core.models import Combatant, CombatState, GameData
from dnd2d.core.party import CampaignState, create_campaign
from dnd2d.data_loader.loader import load_game_data
from dnd2d.ui.assets import AssetProvider
from dnd2d.ui.char_creation_scene import CharCreationScene
from dnd2d.ui.combat_scene import CombatScene
from dnd2d.ui.tavern_scene import TavernScene

_DEFAULT_WINDOW_SIZE: tuple[int, int] = (1280, 720)
_TARGET_FPS: int = 60
_MAX_DT: float = 0.1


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
        self.campaign: CampaignState | None = None
        self.active_scene: _Scene | None = None

    def _open_char_creation(self) -> None:
        assert self.game_data is not None and self.assets is not None
        self.campaign = None
        self.active_scene = CharCreationScene(
            self.game_data,
            self.assets,
            on_character_created=self._on_character_created,
            rng=self.rng,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("D&D 2D — Character Creation")

    def _on_character_created(self, hero: Combatant) -> None:
        assert self.game_data is not None
        self.campaign = create_campaign(hero, self.game_data)
        self._open_tavern()

    def _open_tavern(self) -> None:
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        self.active_scene = TavernScene(
            self.campaign,
            self.game_data,
            self.assets,
            on_embark=self._on_embark,
            on_new_hero=self._open_char_creation,
            screen_size=self.window_size,
        )
        pygame.display.set_caption("D&D 2D — The Hearthstone Tavern")

    def _on_embark(self) -> None:
        assert self.game_data is not None and self.assets is not None and self.campaign is not None
        combat_party = self.campaign.prepare_combat_party()
        self.active_scene = CombatScene(
            self.game_data,
            self.assets,
            rng=self.rng,
            screen_size=self.window_size,
            party=combat_party,
            on_return_to_tavern=self._on_return_to_tavern,
        )
        pygame.display.set_caption("D&D 2D — Combat Arena")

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
            self._open_char_creation()

            running = True
            frames = 0
            while running:
                dt = min(clock.tick(_TARGET_FPS) / 1000.0, _MAX_DT)

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                        break
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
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
