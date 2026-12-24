# Agent Harness — `dnd-2d` (`pygame-ce` RPG)

Harness orientada a especificação adaptada para **Antigravity** e desenvolvimento de um **RPG 2D em turnos/grid com `pygame-ce`**, com foco em protótipo funcional e conteúdo facilmente expansível (história, encontros, itens e inimigos guiados por dados).

## Fluxo no dia a dia

1. **Criar spec + plano proposto**
   - `/harness-spec-create <o que você quer>` ou `harness spec create <o que você quer>`
   - O agente cria `tooling/agent-harness/specs/spec-<id>-<slug>.md` em `Draft`, classifica automaticamente como **`lite`** ou **`full`** e apresenta o **Proposed Plan** para você revisar.
2. **Revisar e ajustar (se necessário)**
   - `/harness-spec-update <spec-id> <mudanças>` (inclusive trocar `lite ↔ full`).
   - Opcional (mais útil em `full`): `/harness-spec-review <spec-id>` para revisão independente.
3. **Aprovar explicitamente**
   - `harness spec approve <spec-id>` (ou aprovação explícita no chat).
4. **Implementar**
   - `/harness-implement <spec-id>` ou `harness implement <spec-id>`

---

## Modos `lite` vs `full`

| Aspecto | `lite` (padrão para tarefas contidas/iterativas) | `full` (sistemas centrais / arquitetura) |
|---|---|---|
| **Quando usar** | Ajustes de UI/HUD, balanceamento, polimento visual, bugfixes, adicionar inimigos/itens/história em schemas existentes (1–3 arquivos). | Motor de turnos/combate, grid/pathfinding, sistema de diálogo/história, schemas novos de dados, save/load, refators amplos. |
| **Execução** | Direta em um passe pelo `spec-implementer`. | Orquestrada via subagentes (`invoke_subagent`): `task-coder` → `qa-reviewer` → `spec-auditor`. |
| **Artefatos** | Apenas o arquivo da própria spec (com `## Delivery & Verification` ao final). | Spec + Plan + Tasks + QA + Audit + Completion Report em `tooling/agent-harness/`. |

---

## Regras técnicas da harness (`pygame-ce-rpg`)

- **Separação rígida entre lógica pura e Pygame:** regras de combate, turnos, grid, dados/RNG injetável, história e loaders ficam em Python puro (sem `import pygame`).
- **Conteúdo *data-driven*:** inimigos, habilidades, itens, encontros e diálogos vivem em arquivos de dados estruturados (ex.: JSON/TOML) validados no carregamento — expandir história e inimigos não deve exigir reescrever o motor.
- **Testes pragmáticos:**
  - **Lógica pura & loaders:** TDD rigoroso com `pytest`.
  - **Renderização, UI, áudio e controles (`pygame-ce`):** sem mocks frágeis de `Surface`; usa *smoke test headless* (`SDL_VIDEODRIVER=dummy`) quando aplicável + **Playtest Checklist** manual para você validar no jogo rodando.
