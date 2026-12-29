# Fenrigaard

@.agent-harness/AGENTS.md

## Claude Code

- The harness rules imported above are shared with Antigravity. The global repository rules always apply; the spec workflows apply only when the user asks for them.
- When the user requests a harness workflow (`/harness-*`, or natural language such as `harness spec create ...`, `harness spec approve ...`, `harness implement ...`), follow the matching agent definition from the workflow-agent map. `harness ...` is a request, not a shell command.
- Implementing an approved `full`-mode spec is an explicit request to use subagents: spawn `spec-researcher`, `task-coder`, `qa-reviewer`, and `spec-auditor` (defined in `.claude/agents/`) as the workflow requires. Never fork your own context for QA or audit.
