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
| [`bank-fixed-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/bank-fixed-incomes) | CDB, RDB, LCI, LCA | `/v2/investments` |
| [`credit-fixed-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/credit-fixed-incomes) | Debêntures, CRI, CRA | `/v2/investments` |
| [`treasure-titles`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/treasure-titles) | Tesouro Direto | `/v2/investments` |
| [`funds`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/funds) | Fundos de investimento | `/v2/investments` |
| [`variable-incomes`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/variable-incomes) | Ações, FIIs, ETFs | `/v2/investments` |
| [`loans`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/loans), [`financings`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/financings) | Empréstimos e financiamentos: saldo devedor, parcelas, CET | `/loans` (ainda não usado) |
| [`unarranged-accounts-overdraft`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/unarranged-accounts-overdraft), [`invoice-financings`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/invoice-financings) | Cheque especial e antecipação de recebíveis | `/loans` (ainda não usado) |
| [`customers`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/customers) | Dados cadastrais do titular | `/identity` (só o documento é lido) |
| [`resources`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/resources) | Recursos (contas, cartões, contratos) cobertos pelo consentimento | `/items/{id}` |
| [`exchanges`](https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/exchanges) | Operações de câmbio | não usado |

## Campos já conferidos

| Campo Open Finance | Campo Pluggy | Obrigatório? | Fonte | Em sync real |
|---|---|---|---|---|
| `IdentifyProduct.gracePeriodDate`: data até a qual não há resgate antecipado | `gracePeriodDate` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `ResponseBankFixedIncomesBalances.incomeTax`: IR provisionado | `taxes` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `ResponseBankFixedIncomesBalances.financialTransactionTax`: IOF provisionado | `taxes2` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `grossAmount` − `blockedBalance` (a carência não é bloqueio) | `amountWithdrawal` | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `IdentifyProduct.issuerInstitutionCnpjNumber`: CNPJ do emissor | `issuer` traz o nome, não o CNPJ | Sim | `bank-fixed-incomes/1.1.0.yml` | NÃO VERIFICADO |
| `CreditCardAccountsTransaction.identificationNumber`: os 4 últimos dígitos do cartão (PF) ou um identificador (PJ) | `creditCardMetadata.cardNumber` | Sim (`required`) | `credit-cards/2.4.0-beta.2.yml` | Preenchido em todas as transações do cartão, com um final por cartão (titular, adicionais e virtuais) |
| `CreditCardAccountsTransaction.billForecastDate`: mês e ano (`AAAA-MM`) em que a transação ou parcela será faturada, em fatura aberta, futura ou fechada | `creditCardMetadata.billForecastDate` | Sim (`required`) na 2.4.0-beta.2; não existe na 2.3.1, a última estável | `credit-cards/2.4.0-beta.2.yml` | Preenchido em todas as transações do cartão, no formato `AAAA-MM`, mas uma mesma fatura fechada tinha compras com dois meses diferentes. Não usado |
| `CreditCardAccountsTransaction.billId`: fatura onde a transação consta, só para fatura fechada | `creditCardMetadata.billId` | Não | `credit-cards/2.4.0-beta.2.yml` | Preenchido nas transações de faturas fechadas (mesmo id do `/bills`) e vazio na fatura aberta. Usado para separar a fatura aberta |
| `CreditCardAccountsTransaction.billPostDate`: data em que a transação entrou na fatura (`0001-01-01` se ainda não entrou) | `creditCardMetadata.billPostDate` | Sim (`required`); a data fictícia só é definida na 2.4.0-beta.2 | `credit-cards/2.4.0-beta.2.yml` | Preenchido; não usado |
