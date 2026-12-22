# grana-mcp

> Fork de [glkwolff/grana-mcp](https://github.com/glkwolff/grana-mcp) focado só em finanças. Este fork remove as partes de cozinha, água, chat web e notificações do original, para que o servidor MCP não acesse a rede, e vai acrescentar investimentos (Pluggy e B3) e importação de extratos de mais bancos.

Servidor MCP **open source, local e somente leitura** para finanças pessoais no Brasil. Você pergunta ao seu cliente MCP (Claude Code, Claude Desktop, Cursor etc.) coisas como *"onde gastamos mais esse mês?"* ou *"quanto está a fatura do cartão?"*, e as respostas vêm das suas próprias contas, via Open Finance, pelo [Meu Pluggy](https://meu.pluggy.ai), que é gratuito para uso pessoal.

## Por que mais um MCP da Pluggy?

- **Configuração guiada:** `grana-mcp init` leva você do zero ao primeiro sync.
- **Casal ou família:** contas de várias pessoas numa visão só, com o gasto separado por dono da conta.
- **Limpeza feita para o Brasil:** tira do gasto o pagamento de fatura (que contaria tudo duas vezes), as transferências entre as pessoas da casa, aplicações em caixinhas/CDB e compras estornadas; conta cada parcela no mês em que é cobrada; categoriza estabelecimentos brasileiros.
- **Privacidade primeiro:** as transações ficam num SQLite no seu computador; o LLM recebe totais por padrão, e nomes de pessoas de fora da casa são mascarados. Veja [docs/privacy.md](docs/privacy.md).
- **Sem Pluggy, se preferir:** importa OFX e CSV exportados do banco.

## Instalação

Precisa do [uv](https://docs.astral.sh/uv/) e de Python 3.12+.

```bash
uvx --from git+https://github.com/throberto/grana-mcp grana-mcp init
```

O assistente explica o Meu Pluggy, abre as páginas, pede o Client ID/Secret (o secret vai para o keyring do sistema), testa a conexão e roda o primeiro sync. O passo a passo detalhado está em [docs/setup-meu-pluggy.md](docs/setup-meu-pluggy.md). As referências do Open Finance Brasil, de onde vêm os dados, estão em [docs/open-finance.md](docs/open-finance.md).

Depois, adicione o servidor no seu cliente MCP. No Claude Code:

```bash
claude mcp add grana --scope user -- uvx --from git+https://github.com/throberto/grana-mcp grana-mcp serve
```

Em outros clientes, o comando do servidor stdio é `uvx --from git+https://github.com/throberto/grana-mcp grana-mcp serve`.

O servidor **só lê o SQLite local** e não acessa a rede. Para manter os dados em dia, agende o sync uma vez por dia (o Meu Pluggy atualiza a cada 24 h):

```bash
grana-mcp sync      # por exemplo, no cron: 0 7 * * * uvx --from git+https://github.com/throberto/grana-mcp grana-mcp sync
grana-mcp doctor    # confere credenciais, autorização, permissões e schema
```

### Fixar uma versão

Os comandos acima usam a `main`. Para usar uma versão estável, acrescente a tag de um [release](https://github.com/throberto/grana-mcp/releases): `uvx --from git+https://github.com/throberto/grana-mcp@v0.2.0 grana-mcp serve`. As mudanças de cada versão estão no `CHANGELOG.md`.

### Atalho no terminal

Os exemplos usam `grana-mcp` direto. Para não digitar o comando `uvx` inteiro toda vez, crie um alias no `~/.zshrc` (ou `~/.bashrc`) e abra um terminal novo:

```bash
alias grana='uvx --from git+https://github.com/throberto/grana-mcp@main --refresh grana-mcp'
```

Depois é só usar `grana category list`, `grana sync` e assim por diante. O `--refresh` sempre puxa a versão mais nova do `main`. Use um alias em vez de uma variável como `$G`: no zsh, a variável não é separada em palavras e o comando falha. Evite também `g`, que costuma ser alias do git.

Se preferir instalar uma vez, sem baixar a cada execução:

```bash
uv tool install git+https://github.com/throberto/grana-mcp@main   # atualize com: uv tool upgrade grana-mcp
```

## O que dá para perguntar

| Ferramenta | Para quê |
|---|---|
| `spending_summary` | Gasto do período por categoria, estabelecimento, pessoa, perfil ou conta |
| `compare_periods` | Um mês contra outro, por categoria |
| `top_merchants` | Onde mais se gastou, em valor e em frequência |
| `recurring_charges` | Assinaturas e cobranças mensais, com mudança de preço |
| `card_bills` | Faturas fechadas, fatura aberta e parcelas futuras. Quando o banco marca as compras que já estão numa fatura fechada, a fatura aberta é calculada a partir das que ainda não estão, e `items=true` lista o que cai nela |
| `balances` | Saldo de cada conta no último sync e, nos cartões, valor em aberto, limite e limite disponível |
| `portfolio` | Carteira de investimentos por tipo, instituição, emissor, perfil ou origem: valor bruto e líquido, IR e IOF provisionados, disponível para resgate, taxa contratada, vencimento e fim da carência |
| `investment_transactions` | Movimentações dos investimentos: aplicações, resgates bruto e líquido, IR e IOF por mês, e quanto cada título de renda fixa rendeu pelo fluxo ("quanto aportei este ano?", "quanto paguei de IR nos resgates?"). A Open Finance só manda 12 meses; o grana guarda o histórico a cada sync |
| `cash_forecast` | Projeção de caixa por pessoa (PF e PJ separadas): saldo de hoje, receitas esperadas, recorrentes debitadas em conta, faturas a vencer e o que falta dos orçamentos, com o saldo no fim do mês com e sem as receitas esperadas e o dia do ponto mais baixo ("quanto vai sobrar até o fim do mês?"). Também lista os compromissos dos próximos meses (parcelas de cartão pelo dono do cartão, financiamentos e recorrentes) e quando cada um termina (veja [Projeção de caixa](#projeção-de-caixa)) |
| `pj_withdrawal` | Quanto dá para tirar da empresa (PJ) agora sem faltar para os impostos e as contas dela ("quanto posso tirar da PJ?"). Veja [Retirada da PJ](#retirada-da-pj) |
| `additional_cards` | Gasto de cada pessoa nos cartões adicionais, por fatura fechada, com a fatura aberta e as parcelas que ainda vêm ("quanto minha mãe gastou no cartão nesta fatura?"). Para quem devolve, também o acerto. Veja [Cartões adicionais por pessoa](#cartões-adicionais-por-pessoa) |
| `loans` | Empréstimos, financiamentos e cheque especial: saldo devedor, parcelas pagas e restantes, CET, taxas, sistema de amortização e últimos pagamentos ("quanto falta pagar do financiamento?") |
| `investment_deadlines` | O que vence ou sai da carência nos próximos N dias (padrão 60). O `board` mostra os próximos 30 dias |
| `board` | Painel da casa: gasto do mês, orçamentos, objetivos, avisos, faturas que vencem nos próximos 10 dias (com o que falta pagar) e vencimentos de investimentos |
| `weekly_digest` | Resumo semanal pronto: faturas e investimentos que vencem, gasto da semana, o que saiu do padrão e avisos de sincronização (veja [Resumo semanal](#resumo-semanal)) |
| `excluded_items` | O que ficou fora do gasto e por quê |
| `find_transactions` | Lançamentos individuais (no máximo 50, com filtro obrigatório) |
| `status` | Conexões, contas, donos, último sync, validade da autorização e o que cada banco liberou no consentimento |
| `set_category_rule` | Corrige uma categoria (grava só no banco local) |

Prompt pronto: `relatorio_mensal` ("faz o relatório de outubro").

## Projeção de caixa

O orçamento (`set_budget`) é uma **meta**: quanto você quer gastar. A projeção (`cash_forecast`) é uma **previsão**: com o que você tem hoje e o que deve entrar e sair, quanto sobra até a data (padrão: fim do mês; até 45 dias à frente).

```
saldo atual das contas (sem investimentos)
+ receitas recorrentes esperadas (salário, pró-labore, aluguel recebido)
− despesas recorrentes debitadas em conta que ainda não saíram
− faturas de cartão que vencem até a data (fechadas: o que falta pagar; aberta: a estimativa)
− o que falta gastar de cada orçamento do mês (quando houver)
= saldo projetado
```

- **Por pessoa.** Com mais de uma pessoa (ex.: PF e PJ), cada uma tem a sua projeção. Uma transferência entre pessoas da casa (o pró-labore da PJ para a PF) é entrada para uma e saída para a outra; na visão consolidada (`consolidated=true`) ela some.
- **Pior caso.** O saldo final vem com e sem as receitas esperadas. Receitas irregulares não viram previsão; uma receita que passou da data sem entrar vira aviso.
- **Cartão.** Assinatura cobrada no cartão sai do caixa na fatura, não no dia da cobrança.
- **Avisos.** Conta sem saldo (OFX/CSV) e saldo com mais de 2 dias aparecem como aviso. Sem orçamento, a projeção não estima gastos variáveis e diz isso.
- **Datas.** Recorrentes seguem o dia do mês de costume. Se nunca caíram em fim de semana ou feriado bancário nacional, a previsão vai para o próximo dia útil.

Os **compromissos** dos próximos meses (padrão 6, `months` até 12) somam, por pessoa, as parcelas de cartão (pelo dono do cartão adicional), as parcelas de financiamento (mediana dos últimos pagamentos) e as recorrentes (estimativa, sem data de fim), e dizem quando cada um termina ("a partir de 2027-04, R$ X/mês a menos").

## Retirada da PJ

Para quem tem uma empresa e vive das retiradas dela. Cadastre uma vez quem recebe:

```bash
grana-mcp pj link empresa ana                 # a Ana recebe as retiradas da empresa
grana-mcp pj link empresa ana --reserva 5000  # deixa sempre R$ 5.000 na empresa
grana-mcp pj available                        # quanto dá para tirar agora
```

```
saldo da empresa
− impostos que ainda vão sair
− contas de costume da empresa que ainda não saíram
− reserva (opcional)
= dá para tirar agora
```

- **Entradas.** As deste mês que ainda não caíram não contam no "agora": aparecem à parte, em quanto mais dá para tirar se elas vierem. As recorrentes do mês que vem contam só para cobrir as contas do mês que vem; sem elas, o grana separa o dinheiro dessas contas já.
- **Impostos.** O grana não calcula imposto. Ele olha os pagamentos em "Impostos e taxas" dos últimos 6 meses, por recebedor, e usa a maior proporção já paga sobre as entradas do mês anterior.
- **Pró-labore.** Mostra 28% das entradas do mês anterior, só para comparar com o valor da contabilidade. O Fator R oficial usa 12 meses de receita e de folha, com encargos, e quem apura é a contabilidade.
- **Projeção de caixa.** Os impostos e as contas entram na projeção da empresa. O que dá para tirar aparece na da pessoa como entrada possível, sem somar no saldo.

## Resumo semanal

O `grana-mcp digest` imprime, em Markdown, o mesmo resumo da ferramenta `weekly_digest`:

- faturas de cartão que vencem nos próximos dias (com o que falta pagar) e a fatura aberta;
- investimentos que vencem ou saem da carência;
- gasto dos últimos 7 dias, comparado com a média semanal das 8 semanas anteriores;
- o que saiu do padrão: categorias com gasto no mês bem acima do normal (pelo menos 50% e R$ 150 a mais que a média dos 3 meses anteriores até o mesmo dia), cobranças recorrentes novas ou com preço novo e orçamentos a partir de 80%;
- último sync, conexões com erro e autorizações perto de expirar;
- uma linha quando a projeção de caixa de alguém fica negativa antes do fim do mês;
- uma linha quando alguém marcado como quem devolve o gasto do cartão adicional tem uma fatura vencida há mais de 7 dias sem devolução;
- uma linha quando o gasto de alguém nos cartões adicionais passa do teto que você definiu ou do costume (veja [Cartões adicionais por pessoa](#cartões-adicionais-por-pessoa)).

```bash
grana-mcp digest                            # próximos 14 dias (--days de 7 a 31)
grana-mcp digest -o ~/Documents/grana-resumo.md --notify
```

O servidor não manda e-mail nem mensagem: o resumo fica na sua máquina. Escolha como ele chega:

- **Notificação e arquivo:** agende o comando com `--notify` (notificação do macOS ou `notify-send` no Linux) e `-o` para guardar o texto completo.
- **No seu cliente MCP:** crie uma tarefa agendada no cliente (por exemplo, uma tarefa semanal no Claude Desktop) com o pedido "chame weekly_digest e me mostre o resumo".

No macOS, um agente do launchd que roda toda segunda às 8h30, depois do sync diário. Salve como `~/Library/LaunchAgents/com.grana-mcp.digest.plist`, troque `SEU_USUARIO` e o caminho do `grana-mcp` (veja com `which grana-mcp`) e carregue com `launchctl load ~/Library/LaunchAgents/com.grana-mcp.digest.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.grana-mcp.digest</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/SEU_USUARIO/.local/bin/grana-mcp</string>
    <string>digest</string>
    <string>--notify</string>
    <string>--output</string>
    <string>/Users/SEU_USUARIO/Documents/grana-resumo.md</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>8</integer><key>Minute</key><integer>30</integer></dict>
</dict>
</plist>
```

No Linux, com cron: `30 8 * * 1 grana-mcp digest --notify -o ~/grana-resumo.md`. No Windows, crie uma tarefa semanal no Agendador de Tarefas que rode `grana-mcp digest -o %USERPROFILE%\grana-resumo.md`.

## Casal ou família

Uma conta do Meu Pluggy pode trazer bancos de mais de uma pessoa. Diga quem é dono de cada conta:

```bash
grana-mcp person add "Ana"
grana-mcp person add "Bia"
grana-mcp account list
grana-mcp account assign 0001 ana        # id da conta ou final do número
```

**Cartões adicionais:** quando a Pluggy informa o final do cartão usado em cada compra, dá para dizer quem usa cada adicional. Os resumos por pessoa e a fatura aberta (`card_bills`) passam a separar esses gastos:

```bash
grana-mcp card list                      # finais vistos nas compras e quem usa cada um
grana-mcp card assign 1234 bia           # "-" no lugar da pessoa volta para o dono da conta
```

### Cartões adicionais por pessoa

`additional_cards` mostra, por pessoa e por fatura fechada, as compras dos cartões dela menos os estornos, as compras da última fatura e as parcelas que ainda vêm. Parcelas contam na fatura em que caem. Por padrão é só gasto: quem usa um adicional costuma ser dependente e não devolve nada.

```bash
grana-mcp card summary                        # gasto de cada pessoa e compras da última fatura
grana-mcp card split <id da compra> ana       # compra feita no cartão da Bia, mas para a Ana
grana-mcp card split <id da compra> ana --valor 40   # só uma parte; numa parcelada, por parcela
grana-mcp card split <id da compra> -         # desfaz
```

**Aviso de gasto acima do teto.** Defina o máximo que a pessoa deveria gastar por fatura, somando os cartões dela:

```bash
grana-mcp card cap bia 1500              # 0 remove
```

O resumo semanal avisa quando a fatura aberta passa do teto, já contando as parcelas que caem nela. Sem teto, o aviso só aparece se o gasto ficar pelo menos 50% e R$ 150 acima da mediana das últimas 6 faturas da pessoa (é preciso ter ao menos 3). Na semana seguinte ao fechamento, vale a fatura que acabou de fechar. Se ninguém passou, nada aparece. O teto é só do grana: não é o limite do cartão nem muda nada no banco.

**Acerto, para quem devolve.** Marque quem paga de volta com `grana-mcp card pays-back bia` (`--nao` desmarca). Só para essas pessoas o grana mostra o que já foi devolvido, o saldo acumulado e, no resumo semanal, a fatura vencida há mais de 7 dias sem devolução. A devolução é reconhecida de três formas:

- **Pelo documento:** Pix ou TED do CPF da pessoa para uma conta do titular, cadastrado com `grana-mcp household add-doc <pessoa>`. Vale mesmo quando o grana tirou a transferência dos gastos por ser interna da casa.
- **Pelo valor:** se a pessoa não tem documento cadastrado, uma transferência de um CPF com o mesmo valor de uma fatura dela (diferença de até R$ 1), em até 45 dias depois do fechamento.
- **Na mão:** `grana-mcp card settle bia --valor 150.50` (dinheiro vivo ou conta não conectada; `--data AAAA-MM-DD`) ou `--zerar --data 2026-06-30` (tudo até essa data está acertado). Registrar uma devolução já marca a pessoa como alguém que devolve.

As devoluções quitam as faturas mais antigas primeiro; o que sobra vira crédito para a próxima.

O id da compra aparece em `card summary` e em `find_transactions`. Pelo Claude, `set_card_spending_cap`, `set_card_pays_back`, `settle_card` e `split_card_purchase` fazem o mesmo, só no banco local. Se o banco não informa o final do cartão, as compras ficam com o titular e a ferramenta avisa.

As transferências entre vocês são reconhecidas pelo CPF dos titulares, que o `sync` lê da Pluggy e guarda **só como hash**. Se precisar, cadastre na mão: `grana-mcp household add-doc ana` (pede o CPF sem mostrar na tela).

## Categorias

Sem LLM, nesta ordem: suas regras → regras embutidas para estabelecimentos brasileiros ([categories_br.toml](src/grana_mcp/rules/categories_br.toml)) → código do estabelecimento (MCC) das compras no cartão, pela tabela de segmentos do Banco Central ([mcc_br.toml](src/grana_mcp/rules/mcc_br.toml)) → categoria da Pluggy traduzida → "Outros". Para corrigir:

```bash
grana-mcp category add "padaria do bairro" Mercado   # palavras inteiras; "uber*" = prefixo
grana-mcp category list
grana-mcp category remove 3
grana-mcp category add 5812 "Alimentação > Restaurante" --match-type mcc   # pelo MCC (ou faixa 5811-5814)
```

Ou peça ao seu cliente MCP: "coloca a padaria do bairro em Mercado".

**Subcategorias:** use `Categoria > Subcategoria` no nome, por exemplo `grana-mcp category add "financiamento veiculo" "Financiamento > Veículo"`. Os resumos por categoria somam tudo em "Financiamento", e `group_by=subcategory` mostra cada tipo. O detalhe de "Financiamento" lista as subcategorias, e filtros e orçamentos aceitam tanto o pai quanto o nome completo.

## Sem Pluggy: OFX e CSV

```bash
grana-mcp import-ofx extrato.ofx --profile ana --person ana
grana-mcp import-csv fatura.csv --profile ana --format nubank-cartao
```

Formatos de CSV: `nubank-cartao`, `nubank-conta` e `generic` (`date,description,amount`). Reimportar o mesmo arquivo não duplica. **Não importe uma conta que também é sincronizada pela Pluggy**, senão tudo conta duas vezes.

## Investimentos

O `grana-mcp sync` também lê as posições de investimento de cada conexão (Pluggy, `GET /v2/investments`). Pela Open Finance vêm o valor bruto e o líquido, a quantidade, a taxa contratada, o indexador e o vencimento. A rentabilidade medida não vem: a especificação do Open Finance só tem a remuneração contratada.

O sync também lê as movimentações de cada posição, inclusive das já resgatadas: aplicações, resgates, IR e IOF retidos. A Open Finance só manda os últimos 12 meses, então o grana guarda o que já leu e o histórico cresce a cada sync. Com isso, a ferramenta `investment_transactions` calcula quanto um título de renda fixa rendeu de fato (saldo atual + resgates − aplicações) quando tem o histórico desde a compra.

Para a carteira de uma corretora que a Open Finance não traz por completo, importe a planilha de **Posição** da Área do Investidor da B3 (investidor.b3.com.br, Extratos > Posição > Baixar Excel):

```bash
grana-mcp import-b3 posicao.xlsx --profile ana --date 2026-12-04
```

Cada importação substitui a anterior do mesmo perfil. As colunas são lidas pelo nome, e abas sem cabeçalho reconhecível são ignoradas. Se a mesma corretora vier pela Pluggy e pela B3, o `portfolio` avisa que pode haver posição contada duas vezes.

## Software, não serviço

O grana-mcp é **só software**. Não existe versão hospedada: cada pessoa roda na própria máquina, com a própria conta da Pluggy, e os mantenedores não operam nada nem recebem dado nenhum. O que o seu cliente MCP recebe vai para o provedor do LLM que você usa (Anthropic, OpenAI etc.); por isso o padrão é enviar só valores somados.

## Desenvolvimento

```bash
uv sync
uv run pytest
uv run ruff check && uv run mypy
uvx pre-commit install    # bloqueia commit de banco, extrato e CPF
```

Os testes usam só dados sintéticos. Nunca commite dados reais, nem anonimizados.

Convenções de idioma, commits (Conventional Commits) e PRs: veja o [CONTRIBUTING.md](CONTRIBUTING.md).

## Créditos

Aprendizados sobre a API da Pluggy e o Meu Pluggy vieram de projetos MIT:
[TrainedLoop/cashbook-mcp](https://github.com/TrainedLoop/cashbook-mcp) e
[brunopedrazza/pluggy-mcp-server](https://github.com/brunopedrazza/pluggy-mcp-server).

A lista de instituições financeiras (código do banco → nome) vem do [BancosBrasileiros](https://github.com/guibranco/BancosBrasileiros) (domínio público), que consolida a lista de participantes do STR do Banco Central. Os nomes são encurtados por `scripts/update_banks.py`; rode o script para atualizar.

## Licença

[MIT](LICENSE)
