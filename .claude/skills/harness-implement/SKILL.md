---
name: harness-implement
description: Implement an approved harness specification directly (lite mode) or via orchestrated independent subagents (full mode).
argument-hint: "<spec-id>"
---

Read `.agent-harness/AGENTS.md` and `.agent-harness/agents/implement-spec.md`
from the project root. Follow the `lite` or `full` workflow declared in the
approved spec identified by the user. In `full` mode, spawn independent
subagents with the `Agent` tool; if spawning is unavailable, stop and provide a
structured handoff.

User input: $ARGUMENTS
