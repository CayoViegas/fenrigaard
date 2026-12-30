"""The continuous world: the walkable map plus everything that opens over it.

Rules live in `core`; this scene routes what the map asks for to the dialogue
overlay, the services, travel, and the menus. Combat is handed to the owner.
"""

from __future__ import annotations

import random
from collections.abc import Callable

import pygame

from fenrigaard.core.events import EventSession
from fenrigaard.core.exploration import (
    EventRequest,
    ExitRequest,
    InteractionRequest,
    MessageRequest,
    ServiceRequest,
)
from fenrigaard.core.models import CombatState, GameData
from fenrigaard.core.party import CampaignState
from fenrigaard.core.world import WorldState
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.dialogue_overlay import DialogueOverlay
from fenrigaard.ui.exploration_scene import ExplorationScene
from fenrigaard.ui.menus import JourneySummary, PauseMenu
from fenrigaard.ui.party_sheet import PartySheet
from fenrigaard.ui.scene_art import SceneArtProvider

_RESTED_TEXT = "Your party takes a long rest and is fully restored."
_DRILL_HINT = "(Continue to begin the drill, Esc to decline.)"


class WorldScene:
    """One campaign's walk through the world."""

    handles_escape = True

    def __init__(
        self,
        campaign: CampaignState,
        world: WorldState,
        data: GameData,
        assets: AssetProvider,
        sprites: CharacterSprites,
        scene_art: SceneArtProvider,
        *,
        on_combat: Callable[[str | None], None],
        on_new_hero: Callable[[], None],
        on_quit: Callable[[], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        """`on_combat` gets an encounter pool id, or None for the training skirmish."""
        self.campaign = campaign
        self.world = world
        self.data = data
        self.assets = assets
        self.sprites = sprites
        self.on_combat = on_combat
        self.on_new_hero = on_new_hero
        self.on_quit = on_quit
        self.screen_size = screen_size

        self.overlay = DialogueOverlay(
            campaign,
            data,
            assets,
            scene_art,
            on_combat=on_combat,
            on_complete=self._on_event_complete,
            rng=rng,
            screen_size=screen_size,
        )
        self.sheet = PartySheet(campaign, data, assets)
        self.sheet_open = False
        self.pause_menu: PauseMenu | None = None
        self.summary: JourneySummary | None = None
        self._drill_offered = False
        self.view = self._build_view()

    # -- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        key = event.key if event.type == pygame.KEYDOWN else None
        if self.summary is not None:
            if self.summary.handle_event(event):
                self._restart_journey()
        elif self.overlay.is_open:
            self._handle_dialogue(event, key)
        elif self.pause_menu is not None:
            self._handle_pause(event)
        elif self.sheet_open:
            if key in (pygame.K_c, pygame.K_ESCAPE):
                self.sheet_open = False
        elif key == pygame.K_ESCAPE:
            self.view.stop()
            self.pause_menu = PauseMenu(self.screen_size)
        elif key == pygame.K_c:
            self.view.stop()
            self.sheet_open = True
        else:
            self.view.handle_event(event)

    def _handle_dialogue(self, event: pygame.event.Event, key: int | None) -> None:
        if key == pygame.K_ESCAPE:
            self._drill_offered = False
        # A running event ignores Escape, so it is never abandoned.
        self.overlay.handle_event(event)
        if self._drill_offered and not self.overlay.is_open:
            self._drill_offered = False
            self.on_combat(None)

    def _handle_pause(self, event: pygame.event.Event) -> None:
        assert self.pause_menu is not None
        choice = self.pause_menu.handle_event(event)
        if choice is None:
            return
        self.pause_menu = None
        if choice == "new_hero":
            self.on_new_hero()
        elif choice == "quit":
            self.on_quit()

    # -- simulation glue --------------------------------------------------

    def update(self, dt: float) -> None:
        if self.summary is not None or self.pause_menu is not None or self.sheet_open:
            return
        if self.overlay.is_open:
            self.overlay.update(dt)
        else:
            self.view.update(dt)

    def after_combat(self, combat_state: CombatState) -> None:
        """Carry a won fight back to the map and to the event that started it, if any."""
        self.campaign.apply_combat_results(combat_state)
        if self.overlay.is_waiting_combat:
            self.overlay.resume_after_combat(combat_state)
        self.set_caption()

    def set_caption(self) -> None:
        pygame.display.set_caption(f"Fenrigaard — {self.world.current_map.name}")

    def _on_request(self, request: InteractionRequest | ExitRequest) -> None:
        # A key pressed while the last step finished would never see its release.
        self.view.stop()
        if isinstance(request, MessageRequest):
            self.overlay.show_message(request.speaker, request.text)
        elif isinstance(request, EventRequest):
            session = EventSession.start(self.data, request.event_id, request.node_id)
            self.overlay.open_event(session)
        elif isinstance(request, ServiceRequest):
            self._offer_service(request)
        else:
            locked = self.world.use_exit(request.source_id, self.campaign.story_flags)
            if locked is not None:
                self.overlay.show_message(locked.speaker, locked.text)
            else:
                self.view = self._build_view()

    def _offer_service(self, request: ServiceRequest) -> None:
        if request.service == "long_rest":
            self.campaign.long_rest()
            text = f"{request.text} {_RESTED_TEXT}"
        else:  # "training"; the map loader rejects any other service.
            self._drill_offered = True
            text = f"{request.text} {_DRILL_HINT}"
        self.overlay.show_message(request.speaker, text)

    def _on_event_complete(self, event_id: str) -> None:
        self.world.resolve_event(event_id)
        self.view.resync()
        if event_id == self.data.journey_order[-1]:
            self.summary = JourneySummary(self.campaign, self.screen_size)

    def _restart_journey(self) -> None:
        self.summary = None
        self.world.reset_journey()
        self.view = self._build_view()

    def _build_view(self) -> ExplorationScene:
        view = ExplorationScene(
            self.world.current,
            self.world.current_map,
            self.campaign,
            self.assets,
            self.sprites,
            on_request=self._on_request,
            screen_size=self.screen_size,
        )
        self.set_caption()
        return view

    # -- rendering --------------------------------------------------------

    def render(self, surface: pygame.Surface) -> None:
        # During an event the dialogue shows HP itself, held back until the die settles.
        self.view.render(surface, show_party=self.overlay.event_id is None)
        self.overlay.render(surface)
        if self.sheet_open:
            self.sheet.render(surface)
        if self.pause_menu is not None:
            self.pause_menu.render(surface)
        if self.summary is not None:
            self.summary.render(surface)
