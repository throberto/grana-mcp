# Como contribuir

Obrigado pelo interesse! Este fork é um servidor MCP **local e somente leitura** para finanças pessoais no Brasil. As regras abaixo valem para pessoas e para agentes (Claude, Copilot etc.).

## Princípios que não mudam

- **Somente leitura.** O cliente da Pluggy só faz `GET` (e o `POST /auth`). Nada de pagamentos, Pix, transferências, refresh ou exclusão de item.
- **Sem rede além da Pluggy.** O servidor MCP não chama outros serviços.
- **Nenhum dado real no repositório.** Nem banco, nem extrato, nem CPF, nem valores, nem anonimizados. Testes usam só dados sintéticos em `tests/fixtures/synthetic/`. O `scripts/check_sensitive.py` e o gitleaks rodam no pre-commit e no CI.
- **Logs sem segredos.** Nunca logar API key, valores, descrições ou documentos; só contagens e ids.

## Idioma

| O quê | Idioma |
|---|---|
| Nomes no código (variáveis, funções, tabelas, colunas) | inglês |
| Comentários e docstrings | inglês |
| README, `docs/`, descrições e respostas das ferramentas MCP | pt-BR |
| Issues, PRs, mensagens de commit e de erro para o usuário | pt-BR |

O público é brasileiro (Open Finance, Pluggy), e o projeto original segue o mesmo padrão.

## Commits e títulos de PR: Conventional Commits

Formato: `tipo(escopo opcional): descrição em pt-BR, no imperativo e sem ponto final`.

| Tipo | Quando usar |
|---|---|
| `feat` | funcionalidade nova |
| `fix` | correção de bug |
| `docs` | só documentação |
| `refactor` | mudança de código sem mudar comportamento |
| `test` | só testes |
| `perf` | desempenho |
| `build` | dependências, empacotamento |
| `ci` | GitHub Actions |
| `chore` | manutenção que não se encaixa acima |
| `revert` | desfaz um commit |

Escopos sugeridos: `pluggy`, `investimentos`, `cartao`, `categorias`, `sync`, `server`, `ofx`, `b3`, `privacidade`.

Exemplos:

```
feat(investimentos): mostra carência e valor líquido para resgate
fix(cartao): considera a data prevista da fatura na fatura aberta
docs: explica como ligar o Meu Pluggy
```

Mudança incompatível: `feat!: ...` e um rodapé `BREAKING CHANGE: ...`.

Os PRs são mergeados com **squash**, então o título do PR vira o commit na `main`. O CI confere se o título segue o formato.

## Versões e releases

O projeto segue [SemVer](https://semver.org/lang/pt-BR/) e o release é automático com o [release-please](https://github.com/googleapis/release-please-action):

1. A cada merge na `main`, o release-please abre ou atualiza um PR "chore(main): release X.Y.Z" com o `CHANGELOG.md` e a versão nova em `pyproject.toml`, `src/grana_mcp/__init__.py` e `uv.lock`.
2. Quando esse PR é mergeado, ele cria a tag `vX.Y.Z` e o release no GitHub.

Como o tipo do commit decide a versão (antes da 1.0):

| Commit | Versão |
|---|---|
| `fix:`, `perf:` | patch (0.1.0 → 0.1.1) |
| `feat:` | minor (0.1.0 → 0.2.0) |
| `feat!:` ou `BREAKING CHANGE:` | minor enquanto for 0.x; major depois da 1.0 |
| `docs:`, `refactor:`, `test:`, `ci:`, `chore:` | não gera release sozinho |

Não edite a versão nem o `CHANGELOG.md` à mão.

## Fluxo

1. Abra (ou escolha) uma issue. Cada melhoria é uma issue com rótulos (`pluggy`, `investimentos`, `cartao`, `categorias`, `esforco-baixo`, `esforco-medio`).
2. Crie um branch a partir da `main` (ex.: `feat/carencia-investimentos`).
3. Abra o PR com `Closes #N` na descrição, para a issue fechar no merge.
4. O CI precisa passar: ruff, mypy, pytest com cobertura mínima de 85%, verificação de dados sensíveis e gitleaks.

## Ambiente

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check && uv run mypy
uvx pre-commit install    # bloqueia commit de banco, extrato e CPF
```

Ao mudar um campo vindo da Pluggy, atualize `docs/pluggy-mapping.md` com a fonte: o link da documentação da Pluggy e, quando houver, o campo equivalente na especificação do Open Finance Brasil. As referências do Open Finance estão em [docs/open-finance.md](docs/open-finance.md).
