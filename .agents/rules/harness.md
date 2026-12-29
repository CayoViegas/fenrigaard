---
trigger: always_on
---

# Spec-driven harness (pygame-ce RPG)

When the user invokes a harness workflow or requests a `harness` workflow (such
as `harness spec create ...`, `harness spec update ...`, `harness spec approve ...`,
`harness implement ...`, or `/harness-*`), read `.agent-harness/AGENTS.md` from
the project root and follow its `lite` / `full` mode rules, role boundaries, and
workflow-agent map.

The Global Repository Rules in `.agent-harness/AGENTS.md` (English-only content,
manual commits only) always apply, even outside harness workflows.

Treat `harness ...` as a natural-language request, not a shell command. Do not
apply a harness workflow to unrelated requests.
