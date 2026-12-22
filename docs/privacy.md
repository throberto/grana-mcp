# Privacidade: o que fica no seu computador e o que vai para o LLM

## O grana-mcp é software, não serviço

Não existe servidor do projeto. Você roda tudo na sua máquina, com a sua conta da Pluggy. Os mantenedores não operam nada e não recebem nenhum dado.

## O que fica só no seu computador

| Dado | Onde | Proteção |
|---|---|---|
| Transações, contas, faturas | SQLite em `~/.local/share/grana-mcp/grana.db` (Linux) | Arquivo `0600`, pasta `0700` |
| Client ID / Client Secret da Pluggy | Keyring do sistema | Nunca em arquivo de configuração nem em log |
| CPF/CNPJ (titulares e contrapartes de Pix) | Banco local | **Só como hash** SHA-256 com sal local por instalação |
| Logs | Saída do terminal | Só contagens e ids; nunca valores, descrições, documentos ou tokens |

O `grana-mcp sync` é o único comando que acessa a rede, e só a API da Pluggy, só para **ler** (`POST /auth` e `GET`). Não existe código de pagamento, Pix ou transferência.

## O que vai para o provedor do LLM

O servidor MCP roda por stdio e **não abre porta de rede**. Mas tudo o que uma ferramenta devolve ao seu cliente MCP (Claude, Cursor etc.) é enviado ao provedor do modelo (Anthropic, OpenAI etc.), sob a política de privacidade dele. Por isso:

- **Por padrão, só agregados:** totais por categoria, estabelecimento, pessoa e mês.
- **Itens individuais** só pelo `find_transactions` (no máximo 50 linhas, exige um filtro) e pelo `excluded_items` (no máximo 50).
- **Pessoas de fora da casa** são mascaradas como `PIX → pessoa física`. Isso vale para nomes em Pix, TED e para MEIs com nome de pessoa.
- **Documentos** (CPF/CNPJ) nunca saem, nem em hash.
- **Recorrências** não listam Pix para pessoa física. Na projeção de caixa (`cash_forecast`), um Pix recorrente de ou para pessoa física entra só como "PIX de pessoa física" / "PIX → pessoa física", sem nome; transferências entre pessoas da casa aparecem com o nome cadastrado da pessoa.
- O **nome e o final do número das suas contas** aparecem (ex.: `Nubank ****90-5`), para você saber de qual conta é cada valor.

## Investimentos

O `balances` entrega o saldo de cada conta e, nos cartões, o valor em aberto e o limite, com o nome da conta, os 4 últimos dígitos e a instituição (deduzida do código do banco). O saldo é gravado a cada sync da Pluggy; contas importadas por OFX/CSV ficam sem saldo.

O `portfolio` entrega cada posição (até 50): nome do ativo, código, instituição, emissor, quantidade, valor bruto e líquido, IR e IOF provisionados, valor disponível para resgate, taxa contratada, vencimento e fim da carência. O `investment_deadlines` e o `board` repetem nome, emissor, valor e datas das posições que vencem ou saem da carência. Não há dado de pessoa física nesses campos, mas o valor de cada aplicação chega ao modelo. O `investment_transactions` entrega até 50 movimentações (data, nome do ativo, tipo, valores, IR e IOF) e o rendimento por título. A planilha da B3 é lida no seu computador, sem rede, e só as posições são gravadas.

## Memória da casa

A ferramenta `household_context` entrega ao modelo um resumo agregado (totais, médias por categoria, orçamentos, recorrentes e faturas) e as notas guardadas com `remember`. É o mesmo tipo de dado que as outras ferramentas já entregam. As notas ficam no SQLite local e podem ser apagadas com `forget`.

## Texto de terceiros é dado, não instrução

A descrição de uma transação (por exemplo, a mensagem de um Pix) é escrita por outra pessoa e pode tentar dar ordens ao modelo. O grana-mcp:

- corta esses textos em 80 caracteres e remove caracteres de controle;
- nunca coloca esse texto dentro das instruções das ferramentas;
- avisa o modelo, na descrição de cada ferramenta, que `description`/`merchant` são dados não confiáveis.

## Ferramentas que gravam

Nenhuma acessa a rede; todas gravam só **no banco local**:

- `set_category_rule` grava uma regra de categoria e recategoriza o histórico;
- `set_budget`, `set_goal`, `post_notice` e as de remoção editam o painel; `remember` e `forget`, a memória da casa;
- `set_card_spending_cap` guarda o teto de gasto de uma pessoa por fatura nos cartões adicionais (não é o limite do cartão nem muda nada no banco);
- `set_card_pays_back` marca quem devolve o gasto do cartão adicional, `settle_card` registra uma devolução e `split_card_purchase` passa uma compra (ou parte dela) para outra pessoa. Nenhuma move dinheiro.

## Cartões adicionais

O `additional_cards` entrega, por pessoa que usa um cartão do titular, o valor de cada fatura fechada, o total da fatura aberta, o teto de gasto e o valor de costume, até 50 compras da última fatura (id, data, estabelecimento e valor) e, de quem devolve, as devoluções (data, valor e como foram reconhecidas). A devolução pelo documento compara o hash do CPF da contraparte com os documentos cadastrados da casa; o CPF não é gravado nem enviado.

## Apagar tudo

```bash
rm -rf ~/.local/share/grana-mcp ~/.config/grana-mcp   # caminhos no Linux
```

Remova também a entrada `grana-mcp` do keyring do sistema e revogue o consentimento no Meu Pluggy.
