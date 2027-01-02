"""The continuous world: the walkable map plus everything that opens over it.

Rules live in `core`; this scene routes what the map asks for to the dialogue
overlay, the services, travel, the menus, and fights on the map.
"""

from __future__ import annotations

import random
from collections.abc import Callable

import pygame

from fenrigaard.core.battle import MapBattle, finish_map_battle, start_map_battle
from fenrigaard.core.events import EventSession
from fenrigaard.core.exploration import (
    EventRequest,
    ExitRequest,
    InteractionRequest,
    MessageRequest,
    ServiceRequest,
)
from fenrigaard.core.models import CombatOutcome, GameData
from fenrigaard.core.party import CampaignState
from fenrigaard.core.world import WorldState
from fenrigaard.ui.assets import AssetProvider
from fenrigaard.ui.character_sprites import CharacterSprites
from fenrigaard.ui.combat_hud import CombatHud
from fenrigaard.ui.dialogue_overlay import DialogueOverlay
from fenrigaard.ui.exploration_scene import ExplorationScene
from fenrigaard.ui.menus import JourneySummary, PauseMenu
from fenrigaard.ui.party_sheet import PartySheet
from fenrigaard.ui.scene_art import SceneArtProvider

_RESTED_TEXT = "Your party takes a long rest and is fully restored."
_DRILL_HINT = "(Continue to begin the drill, Esc to decline.)"
_DRILL_MAP_ID = "practice"  # Its first encounter is the drill.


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
        on_game_over: Callable[[], None],
        on_new_hero: Callable[[], None],
        on_quit: Callable[[], None],
        rng: random.Random | None = None,
        screen_size: tuple[int, int] = (1280, 720),
    ) -> None:
        self.campaign = campaign
        self.world = world
        self.data = data
        self.assets = assets
        self.sprites = sprites
        self.on_game_over = on_game_over
        self.on_new_hero = on_new_hero
        self.on_quit = on_quit
        self.rng = rng if rng is not None else random.Random()
        self.screen_size = screen_size

        self.overlay = DialogueOverlay(
            campaign,
            data,
            assets,
            scene_art,
            on_combat=self.start_fight,
            on_complete=self._on_event_complete,
            rng=self.rng,
            screen_size=screen_size,
        )
        self.sheet = PartySheet(campaign, data, assets)
        self.sheet_open = False
        self.pause_menu: PauseMenu | None = None
        self.summary: JourneySummary | None = None
        self._drill_offered = False
        self.hud: CombatHud | None = None
        """Set while a fight is being played on the map."""
        self.view = self._build_view()

    # -- input ------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        key = event.key if event.type == pygame.KEYDOWN else None
        if self.summary is not None:
            if self.summary.handle_event(event):
                self._restart_journey()
        elif self.hud is not None:
            self._handle_fight(event, key)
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
            self._start_drill()

    def _handle_fight(self, event: pygame.event.Event, key: int | None) -> None:
        assert self.hud is not None
        if self.pause_menu is not None:
            self._handle_pause(event)
        elif key == pygame.K_ESCAPE and not self.hud.wants_escape:
            self.hud.release_keys()
            self.pause_menu = PauseMenu(self.screen_size)
        else:
            self.hud.handle_event(event)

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
        if self.hud is not None:
            self.hud.update(dt)
        elif self.overlay.is_open:
            self.overlay.update(dt)
        else:
            self.view.update(dt)

    # -- fights -----------------------------------------------------------

    def start_fight(self, encounter_id: str, *, drill: bool = False) -> None:
        """Play the current map's encounter around the leader."""
        self.view.stop()
        map_battle = start_map_battle(
            self.world.current,
            self.world.current_map,
            encounter_id,
            self.campaign,
            self.data,
            self.rng,
        )
        self.hud = CombatHud(
            self.view,
            map_battle,
            self.world.current_map,
            self.data,
            on_finished=lambda outcome: self._finish_fight(map_battle, drill=drill),
            rng=self.rng,
            screen_size=self.screen_size,
        )

    def _start_drill(self) -> None:
        self.world.teleport(_DRILL_MAP_ID)
        self.view = self._build_view()
        self.start_fight(self.world.current_map.encounters[0].id, drill=True)

    def _finish_fight(self, map_battle: MapBattle, *, drill: bool) -> None:
        """Hand the map back and go on: Game Over, home from the drill, or the event."""
        # First of all, so the event never resolves over a grid holding combatants.
        finish_map_battle(map_battle, self.campaign)
        self.hud = None
        combat = map_battle.battle.combat
        if combat.outcome is CombatOutcome.DEFEAT:
            self.on_game_over()
        elif drill:
            self.world.return_from_teleport()
            self.view = self._build_view()
        else:
            # Beaten foes leave with their event; do not show them standing until then.
            leaving = {n.id for n in self.world.current_map.npcs if n.hide_after_event}
            self.view.hide_npcs(
                npc_id
                for cid, npc_id in map_battle.npc_ids.items()
                if npc_id in leaving
                and combat.combatants[cid].team == "enemy"
                and not combat.combatants[cid].is_alive
            )
            self.view.resync()
            if self.overlay.is_waiting_combat:
                self.overlay.resume_after_combat(combat)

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
        if self.hud is not None:
            self.hud.render(surface)
        else:
            self.view.render(surface, show_party=self.overlay.event_id is None)
            self.overlay.render(surface)
        if self.sheet_open:
            self.sheet.render(surface)
        if self.pause_menu is not None:
            self.pause_menu.render(surface)
        if self.summary is not None:
            self.summary.render(surface)
