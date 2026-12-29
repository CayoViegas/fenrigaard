"""Entry point for launching the Fenrigaard prototype."""

from __future__ import annotations

from fenrigaard.ui.app import GameApp


def main() -> None:
    """Launch the playable pygame-ce combat arena."""
    GameApp().run()


if __name__ == "__main__":
    main()
