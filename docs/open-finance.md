# Open Finance Brasil: referências

O grana não fala direto com o Open Finance: ele lê o que a Pluggy (Meu Pluggy) repassa. Mas a Pluggy só entrega o que as instituições mandam pelo Open Finance Brasil, então a especificação oficial é a fonte para saber **o que existe**, **o que é obrigatório** e **o que cada campo quer dizer**. A documentação da Pluggy diz **como** o dado chega até nós.

Use as duas juntas. Ao mapear um campo novo, cite em `docs/pluggy-mapping.md` o campo da Pluggy e, quando houver, o campo equivalente do Open Finance.

## Onde consultar

- **Área do Desenvolvedor (padrões, guias, versões):** https://openfinancebrasil.atlassian.net/wiki/spaces/OF/overview
  - Especificações de APIs: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17367659/Especifica+es+de+APIs
  - Dados Cadastrais e Transacionais (Fase 2): https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17369300/Dados+Cadastrais+e+Transacionais+-+DC
  - API Cartão de Crédito: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17370864/DC+API+-+Cart+o+de+Cr+dito
  - API Contas: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17371726/DC+API+-+Contas
- **Especificações das APIs (OpenAPI 3.0, versão atual e anteriores):** https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis
- **Banco Central (regulação):** https://www.bcb.gov.br/estabilidadefinanceira/openfinance

O portal e o repositório nem sempre estão na mesma versão (o portal pode anunciar uma versão que no repositório ainda é `beta`). Ao citar um campo, cite também a versão do YAML.

Cada campo das especificações é marcado como obrigatório, opcional ou condicional (lista `required` do schema). Campo obrigatório ainda pode vir vazio ou genérico em alguma instituição, e a Pluggy pode não repassar. Por isso, o que só a especificação garante fica marcado como **NÃO VERIFICADO** no mapeamento até aparecer num sync real.

## APIs de dados que interessam ao grana

| API (pasta em `swagger-apis`) | O que traz | Na Pluggy |
|---|---|---|
| [`accounts`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/accounts) | Contas de depósito, poupança e pagamento pré-paga: saldos, limites e transações | `/accounts`, `/v2/transactions` |
| [`credit-cards`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/credit-cards) | Cartão de crédito: limites, faturas e transações (com o final do cartão em `identificationNumber`) | `/accounts` (CREDIT), `/v2/transactions`, `/bills` |
| [`bank-fixed-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/bank-fixed-incomes) | CDB, RDB, LCI, LCA, com movimentações dos últimos 12 meses | `/v2/investments`, `/investments/{id}/transactions` (ferramenta `investment_transactions`) |
| [`credit-fixed-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/credit-fixed-incomes) | Debêntures, CRI, CRA | `/v2/investments` |
| [`treasure-titles`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/treasure-titles) | Tesouro Direto | `/v2/investments`, `/investments/{id}/transactions` |
| [`funds`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/funds) | Fundos de investimento | `/v2/investments`, `/investments/{id}/transactions` |
| [`variable-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/variable-incomes) | Ações, FIIs, ETFs | `/v2/investments` |
| [`loans`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/loans), [`financings`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/financings) | Empréstimos e financiamentos: saldo devedor, parcelas, CET | `/loans` (ferramenta `loans`) |
| [`unarranged-accounts-overdraft`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/unarranged-accounts-overdraft), [`invoice-financings`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/invoice-financings) | Cheque especial e antecipação de recebíveis | `/loans` (ferramenta `loans`) |
| [`customers`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/customers) | Dados cadastrais do titular | `/identity` (só o documento é lido) |
| [`resources`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/resources) | Recursos (contas, cartões, contratos, investimentos) cobertos pelo consentimento, com status | `/items/{id}/resources` (mostrado no `status`) |
| [`exchanges`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/exchanges) | Operações de câmbio | não usado |

## Campos já conferidos

| Campo Open Finance | Campo Pluggy | Obrigatório? | Fonte | Em sync real |
|---|---|---|---|---|
| `IdentifyProduct.gracePeriodDate`: data até a qual não há resgate antecipado | `gracePeriodDate` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `ResponseBankFixedIncomesBalances.incomeTax`: IR provisionado | `taxes` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `ResponseBankFixedIncomesBalances.financialTransactionTax`: IOF provisionado | `taxes2` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `grossAmount` − `blockedBalance` (a carência não é bloqueio) | `amountWithdrawal` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `IdentifyProduct.issuerInstitutionCnpjNumber`: CNPJ do emissor | `issuer` traz o nome, não o CNPJ | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `Remuneration` (`preFixedRate`, `postFixedIndexerPercentage`, `indexer`): remuneração contratada. Não há campo de rentabilidade realizada | `rate`, `rateType`, `fixedAnnualRate`; `annualRate` e `lastMonthRate` vêm `null` | Condicional ao indexador | `bank-fixed-incomes/1.1.0.yml` | `annualRate`, `lastMonthRate` e `amountProfit` `null` em todas as posições |
| `BankFixedIncomesTransactions.incomeTax`: IR recolhido na transação | `expenses.incomeTax` | Condicional (obrigatório na `SAIDA` quando se aplica) | `bank-fixed-incomes/1.1.0.yml` | Preenchido nos resgates; usado |
| `BankFixedIncomesTransactions.financialTransactionTax`: IOF recolhido | `expenses.iof` | Condicional, como o IR | `bank-fixed-incomes/1.1.0.yml` | `0` ou `null`; usado |
| `BankFixedIncomesTransactions.type`: `ENTRADA` ou `SAIDA` | `movementType`; em fundos também em `description` | Sim | `bank-fixed-incomes/1.1.0.yml` | Em fundos, `description` = `SAIDA` com `type` = `BUY` (come-cotas); `description` vence `type` |
| `CreditCardAccountsTransaction.identificationNumber`: os 4 últimos dígitos do cartão (PF) ou um identificador (PJ) | `creditCardMetadata.cardNumber` | Sim (`required`) | `credit-cards/2.4.0-beta.2.yml` | Preenchido em todas as transações do cartão, com um final por cartão (titular, adicionais e virtuais) |
| `CreditCardAccountsTransaction.billForecastDate`: mês e ano (`AAAA-MM`) em que a transação ou parcela será faturada, em fatura aberta, futura ou fechada | `creditCardMetadata.billForecastDate` | Sim (`required`) na 2.4.0-beta.2; não existe na 2.3.1, a última estável | `credit-cards/2.4.0-beta.2.yml` | Preenchido em todas as transações do cartão, no formato `AAAA-MM`, mas uma mesma fatura fechada tinha compras com dois meses diferentes. Não usado |
| `CreditCardAccountsTransaction.billId`: fatura onde a transação consta, só para fatura fechada | `creditCardMetadata.billId` | Não | `credit-cards/2.4.0-beta.2.yml` | Preenchido nas transações de faturas fechadas (mesmo id do `/bills`) e vazio na fatura aberta. Usado para separar a fatura aberta |
| `CreditCardAccountsTransaction.payeeMCC`: código da categoria do estabelecimento (MCC) | `creditCardMetadata.payeeMCC` | Não | `credit-cards/2.3.1.yml` e `2.4.0-beta.2.yml` | Preenchido em quase todas as compras de um cartão. Usado para categorizar (tabela do Banco Central em `rules/mcc_br.toml`) |
| `LoansPayments.contractOutstandingBalance`: valor para liquidar a dívida hoje | `payments.contractOutstandingBalance` | Sim (`required`) | `loans/2.5.0.yml` | Preenchido; usado como saldo devedor |
| `LoansContract.CET`: custo efetivo total, taxa percentual anual | `CET` | Sim (`required`) | `loans/2.5.0.yml` | Preenchido, como fração (`0.29` = 29%); passa de 1 no cheque especial |
| `LoansInstalments.contractRemainingNumber`: prazo remanescente na unidade de `typeContractRemaining` | `installments.contractRemainingNumber` | Condicional (exceto `SEM_PRAZO_REMANESCENTE`) | `loans/2.5.0.yml` | Preenchido; em meses no financiamento, em dias no cheque especial |
| `LoansPayments.totalRemainingAmount`: soma das parcelas a vencer e vencidas | `totalRemainingAmount` | Só para `CREDITO_PESSOAL_CLEAN` | `loans/2.5.0.yml` | `null`; não usado |
| `CreditCardAccountsTransaction.billPostDate`: data em que a transação entrou na fatura (`0001-01-01` se ainda não entrou) | `creditCardMetadata.billPostDate` | Sim (`required`); a data fictícia só é definida na 2.4.0-beta.2 | `credit-cards/2.4.0-beta.2.yml` | Preenchido; não usado |

## O que cada banco libera (API Resources)

A API `resources` (`resources/3.0.0.yml`) lista cada produto coberto pelo consentimento com um `type` e um `status`. O `status` do grana mostra isso por conexão, agrupado por produto:

| `status` | No grana | O que quer dizer |
|---|---|---|
| `AVAILABLE` | disponível | Liberado e com consentimento autorizado |
| `UNAVAILABLE` | indisponível | Não está mais disponível, por exemplo conta encerrada. Títulos já resgatados costumam aparecer assim |
| `TEMPORARILY_UNAVAILABLE` | temporariamente indisponível | Bloqueio temporário na instituição, por exemplo suspeita de fraude. Gera aviso |
| `PENDING_AUTHORISATION` | aguardando autorização | Falta uma aprovação no banco, por exemplo conta com mais de um titular. Gera aviso |

Os tipos `LOAN`, `FINANCING`, `UNARRANGED_ACCOUNT_OVERDRAFT`, `INVOICE_FINANCING` e `EXCHANGE` aparecem marcados como "o grana não lê", porque o grana ainda não busca empréstimos, financiamentos nem câmbio. Numa conexão Meu Pluggy real, a lista veio preenchida embora o conector apareça com `isOpenFinance = false`.

## Parcelas e fatura aberta: especificação × Pluggy × o que chega

**O que a especificação diz** (`credit-cards/2.4.0-beta.2.yml`, `CreditCardAccountsTransaction`):

- As listas de transações (`/transactions`, `/transactions-current`) trazem "transações após conciliado". Nada obriga a instituição a mandar parcelas futuras antes de serem lançadas.
- Cada parcela é uma transação, com `chargeIdentificator` (número da parcela) e `chargeNumber` (quantidade). O `transactionDateTime` "deve ser idêntico em todas as parcelas", ou seja, a data da compra.
- `billId` identifica a fatura onde a transação consta e só vem em fatura fechada.
- `billForecastDate` (`AAAA-MM`) é o mês "em que a transação/parcela será faturada, podendo ser uma fatura aberta, futura ou fechada". Para transação futura, o mês pode mudar se o cliente mudar o ciclo. O campo não existe na 2.3.1, a última versão estável.
- `billPostDate` é a data em que a transação entrou na fatura, ou `0001-01-01` enquanto não entrou.

**O que a Pluggy diz** ([parcelamento](https://docs.pluggy.ai/en/docs/products/credit-card-installments.md)): há dois padrões de banco. No **A**, todas as parcelas chegam de uma vez: a primeira com a data da compra e as demais com o `billPostDate`. No **B**, cada parcela só chega quando a fatura dela fecha, já com `billId` e `POSTED`. Na fatura aberta, tudo vem `PENDING` e sem `billId`. Os campos `installmentNumber`/`totalInstallments` da Pluggy correspondem a `chargeIdentificator`/`chargeNumber`, e `paymentType` `SINGLE`/`INSTALLMENT` corresponde a `A_VISTA`/`A_PRAZO`.

**O que chegou numa conexão real:**

- Parcelas no padrão B: a parcela da fatura aberta ainda não existe como transação. Por isso o grana prevê a próxima parcela de cada compra parcelada da fatura anterior. A conta bateu com o app do banco.
- Compras da fatura aberta: `PENDING`, sem `billId`, como diz a Pluggy.
- `billId` nas transações bate com os ids do `/bills`.
- Divergência 1: numa mesma fatura fechada havia compras com dois `billForecastDate` diferentes, e as da fatura aberta repetiam o mês das últimas compras da fatura fechada. O campo não serve para dizer em qual fatura a compra cai.
- Divergência 2: uma fatura antiga trazia, com o `billId` dela, parcelas de meses seguintes (com `billForecastDate` até meses à frente e a data da compra). Pela especificação, `billId` é a fatura onde a transação consta, então essas parcelas não deveriam estar ali. O grana não as conta na fatura aberta.
- Também apareceu uma cópia pendente, sem `billId`, de uma compra já lançada numa fatura fechada.

