# Skill: Human Verification Loop

## Definition

In a 2D `pygame-ce` game, automated tests prove logic correctness, while the human player verifies visuals, layout, audio, and game feel.

## Verification Labels

Always distinguish verification status honestly:
- **Automated (`pytest`)**: unit/integration tests executed and passed.
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`)**: game/scene startup, tick, and render ran without crashing.
- **User Playtest Needed / User Verified**: visual layout, animations, controls, audio, or gameplay feel requiring live window playtesting.
- **Not Verified**: checks prepared or skipped without execution.

## Rules

- Run `pytest` locally whenever possible.
- Never claim tests passed when they were not executed.
- Whenever a change touches Pygame rendering, UI/HUD, camera, audio, or controls, include a concise **Playtest Checklist**:
  1. Exact command to launch the game on Windows/PowerShell.
  2. Specific inputs/actions to try.
  3. Expected visual, audio, or gameplay results to confirm.
- If the repository does not yet have a test suite, set up minimal `pytest` tests for pure logic rather than inventing a heavy custom test harness.
