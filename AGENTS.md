# Guia Operacional para Agentes (`AGENTS.md`)

Este repositório segue regras estritas de engenharia enxuta, segurança e rastreabilidade documental.

## 1. Skills Locais Utilizadas (pasta `.agents/`, ignorada no Git)

Embora `.agents/` esteja no `.gitignore` para manter o repositório remoto limpo, o desenvolvimento local utiliza três skills:

1. **Ponytail (`.agents/skills/ponytail`)** — **Modo padrão `full`**:
   - Pare no primeiro degrau viável da escada: YAGNI → Reuse → Standard Library → Native Platform → Installed Dependency → Minimum Implementation.
   - Prefira deletar a adicionar; código entediante a abstrações especulativas.
   - Sempre marque atalhos deliberados com `# ponytail: <teto conhecido>; <condição de upgrade>`.
2. **Superpowers (`.agents/skills/skill-superpowers-polished`)**:
   - Specs de design em `docs/superpowers/specs/YYYY-MM-DD-<topico>-design.md`.
   - Planos de execução e roadmap em `docs/superpowers/plans/YYYY-MM-DD-<feature>.md`.
   - Sempre validar design/spec antes de codar e aplicar TDD + verificação antes de concluir.
3. **ELI5 (`.agents/skills/eli5`)**:
   - Usar para construir relatórios executivos visuais (HTML com analogias simples e pouco texto) destinados à gerência.
4. **Graphify (`graphify-out/`, ignorada no Git)**:
   - Sempre que `graphify-out/graph.json` existir, consultar primeiro via `graphify query "<pergunta>" --budget 1500` (ou `graphify path` / `graphify explain`) para reduzir consumo de tokens antes de ler arquivos inteiros.
   - Ao fechar a sessão do dia (após alterações de código), atualizar o grafo incrementalmente com `/graphify --update` (re-extração AST).

## 2. Regras Inegociáveis de Segurança e Operação

- **NUNCA** commitar `.env`, `WIKIDADOS_API_KEY`, `WIKIDADOS_API_SECRET` ou dumps reais contendo placas/motoristas/LGPD.
- **NUNCA** logar segredos: use sempre `wikidados.logging_config.configure_logging()` (JSON com sanitização automática).
- **Cuidado com overhead na API WikiDados**:
  - Não executar loops de polling agressivo nem consultas históricas massivas sem paginação/janelas curtas e aprovação.
  - Preferir `endpointWebhook` (push) a polling para rastreio em tempo real.
- **Restrições de infraestrutura (VPS Hostinger)**:
  - 1 vCPU, 4 GB RAM (~50% já consumido por outros serviços).
  - Limite alvo do container desta aplicação: **≤ 128 MB RAM** e **≤ 0.5 CPU**.
  - Reaproveitar o container **PostgreSQL** já existente na VPS usando um schema dedicado (`wikidados`).

## 3. Disciplina Documental e Git

- **Regras de negócio aditivas**: sempre que descobrir um comportamento novo de uma rota da API WikiDados (códigos HTTP, campos nulos, limites, fusos horários), **acrescente** (não apague histórico) em [docs/REGRAS_NEGOCIO_ROTAS.md](docs/REGRAS_NEGOCIO_ROTAS.md).
- **Commits**: usar Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`).
- **CHANGELOG**: atualizar `[Unreleased]` em [CHANGELOG.md](CHANGELOG.md) a cada entrega relevante.
- **ADRs**: registrar decisões arquiteturais relevantes em `docs/adr/NNNN-titulo.md`.
