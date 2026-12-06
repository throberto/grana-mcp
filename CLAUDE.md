# Instruções para agentes

Siga o [CONTRIBUTING.md](CONTRIBUTING.md). O essencial:

- Código, comentários e docstrings em inglês. README, `docs/`, textos das ferramentas MCP, issues, PRs e commits em pt-BR.
- Commits e títulos de PR em Conventional Commits: `tipo(escopo): descrição em pt-BR`.
- Somente leitura: nenhuma chamada que escreva na Pluggy. Nenhuma rede além da Pluggy.
- Nunca commitar dados reais (banco, extrato, CPF, valores), nem anonimizados. Testes só com dados sintéticos.
- Antes de abrir o PR: `uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest`.
- Campos novos da Pluggy: documentar a fonte em `docs/pluggy-mapping.md`, citando também a especificação do Open Finance Brasil quando houver ([docs/open-finance.md](docs/open-finance.md)).
- Não incluir linhas `Claude-Session`, links de sessão nem "Requested by" em commits e PRs deste repositório.
