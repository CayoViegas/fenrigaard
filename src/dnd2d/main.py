"""Entry point for launching the D&D 2D combat prototype."""

from __future__ import annotations

from dnd2d.ui.app import GameApp


def main() -> None:
    """Launch the playable pygame-ce combat arena."""
    GameApp().run()


if __name__ == "__main__":
    main()
