"""Main pygame-ce application host and frame loop."""

from __future__ import annotations

import random
from pathlib import Path

import pygame

from dnd2d.data_loader.loader import load_game_data
from dnd2d.ui.assets import AssetProvider
from dnd2d.ui.combat_scene import CombatScene

_DEFAULT_WINDOW_SIZE: tuple[int, int] = (1280, 720)
_TARGET_FPS: int = 60
_MAX_DT: float = 0.1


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
    """Host the pygame-ce display, clock, and active scene."""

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

    def run(self, *, max_frames: int | None = None) -> None:
        """Initialize pygame-ce and run the combat arena loop until quit."""
        pygame.init()
        try:
            screen = pygame.display.set_mode(self.window_size)
            pygame.display.set_caption("D&D 2D — Combat Arena")
            clock = pygame.time.Clock()

            game_data = load_game_data(self.data_dir)
            assets = AssetProvider(self.assets_dir)
            scene = CombatScene(
                game_data,
                assets,
                rng=self.rng,
                screen_size=self.window_size,
            )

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
                    scene.handle_event(event)

                if not running:
                    break

                scene.update(dt)
                scene.render(screen)
                pygame.display.flip()

                frames += 1
                if max_frames is not None and frames >= max_frames:
                    running = False
        finally:
            pygame.quit()
