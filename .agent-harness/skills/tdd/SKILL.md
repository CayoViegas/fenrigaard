# Skill: TDD (Pragmatic for Games)

## Definition

Apply Red-Green-Refactor (`pytest`) strictly to **pure game logic and data loaders**, and use headless smoke checks + manual playtesting for **Pygame rendering, UI, audio, and input feel**.

---

## Where TDD Is Mandatory

Always follow Red-Green-Refactor (`pytest`) for pure Python modules:
- Combat math, dice rolls, damage/healing, status effects, turn order
- Grid math, movement range, pathfinding, line-of-sight, targeting
- Inventory, equipment, leveling, party/character state
- Dialogue/story state machines, flags, quests, branching conditions
- Content data loaders, schema validation, and save/load serialization
- Enemy AI decision logic (with injected `random.Random`)

### Red-Green-Refactor Cycle
1. **Red**: Write or update a `pytest` test that fails for the missing behavior. Verify it fails for the right reason.
2. **Green**: Implement the smallest clean change to make the test pass.
3. **Refactor**: Improve clarity while keeping all tests green.

---

## Where Strict Unit-Test TDD Does Not Apply

Do **not** force unit-test-first TDD or mock `pygame.Surface` / `pygame.draw` for:
- Rendering, sprite blitting, animations, particles, camera smoothing
- HUD/menu visual layout, fonts, colors, spacing
- Audio playback and volume feel
- Raw Pygame input responsiveness

For these layers:
- Keep them thin so business rules stay in the tested pure-logic layer.
- Run a headless smoke test (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) when practical to ensure scenes initialize, tick, and render without raising exceptions.
- Provide a concrete manual **Playtest Checklist** (`human-verification-loop`).

---

## Verification Honesty

- Never claim tests passed unless actually executed.
- If tests cannot run in the environment, prepare them, state exact run commands, mark them `Not Verified`, and ask the user for results.
