# Skill: Sandbox Awareness

## Definition

Operate cleanly within the local Windows environment, in either Claude Code or Antigravity.

## Rules

- The default shell is Windows PowerShell 5.1 (avoid POSIX-only utilities or `&&` chaining in PowerShell 5.1; use `;` and `$LASTEXITCODE` when needed).
- Do not assume internet access, Docker, or Make.
- Agents cannot visually inspect live `pygame-ce` windows. For automated smoke verification of Pygame scenes, run with `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`, and hand off visual/feel checks to the user via `human-verification-loop`.
- Report environmental limitations honestly and use the safest working alternative.
