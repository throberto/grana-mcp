# Open Finance Brasil: referências

O grana não fala direto com o Open Finance: ele lê o que a Pluggy (Meu Pluggy) repassa. Mas a Pluggy só entrega o que as instituições mandam pelo Open Finance Brasil, então a especificação oficial é a fonte para saber **o que existe**, **o que é obrigatório** e **o que cada campo quer dizer**. A documentação da Pluggy diz **como** o dado chega até nós.

Use as duas juntas. Ao mapear um campo novo, cite em `docs/pluggy-mapping.md` o campo da Pluggy e, quando houver, o campo equivalente do Open Finance.

## Onde consultar

- **Área do Desenvolvedor (padrões, guias, versões):** https://openfinancebrasil.atlassian.net/wiki/spaces/OF
- **Especificações das APIs (OpenAPI 3.0, versão atual e anteriores):** https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis
- **Banco Central (regulação):** https://www.bcb.gov.br/estabilidadefinanceira/openfinance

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
