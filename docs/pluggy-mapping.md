# Mapeamento Pluggy → modelo interno

Resolve os pontos em aberto **U3** e **U4** do plano. Cada campo cita a fonte. O que não foi possível confirmar está marcado como **NÃO VERIFICADO**. Esses pontos precisam ser conferidos no primeiro sync real e, se for o caso, corrigidos aqui e no código.

Fontes (consultadas em 15/11/2026):

- **[TX]** Transaction: https://docs.pluggy.ai/en/docs/products/transactions.md
- **[OAS]** OpenAPI oficial: https://docs.pluggy.ai/openapi/pluggy-api.json (schemas `Transaction`, `CreditCardMetadata`, `PaymentData`, `PaymentDataParticipant`, `Document`, `Account`, `Item`, `CursorPageResponseTransactions`)
- **[BC]** Basic concepts (paginação): https://docs.pluggy.ai/en/docs/reference/basic-concepts.md
- **[AUTH]** Authentication: https://docs.pluggy.ai/en/docs/reference/authentication.md
- **[MP]** Meu Pluggy: https://docs.pluggy.ai/en/docs/guides/meu-pluggy-personal-use.md
- **[CYC]** Cartão e ciclo de fatura: https://docs.pluggy.ai/en/docs/products/credit-card-statement-cycle.md
- **[INST]** Parcelamento: https://docs.pluggy.ai/en/docs/products/credit-card-installments.md
- **[PD]** Cobertura de Payment Data: https://docs.pluggy.ai/en/docs/open-finance/payment-data.md
- **[CAT]** Categorização: https://docs.pluggy.ai/en/docs/products/transaction-categorization.md
- **[RL]** Rate limits: https://docs.pluggy.ai/en/docs/reference/rate-limits.md
- **[ID]** Identity: https://docs.pluggy.ai/en/docs/products/identity.md, `GET /identity?itemId=` (operationId `identity-find-by-item`) e schema `IdentityResponse` na [OAS]; cobertura em https://docs.pluggy.ai/en/docs/connections/connectors-coverage.md e https://docs.pluggy.ai/en/docs/connections/identity-coverage.md (consultados em 15/11/2026)
- **[BILL]** Credit Card Bills: https://docs.pluggy.ai/en/docs/products/credit-card-bills.md (consultado em 15/11/2026; schemas `Bill`, `BillPayment` e `BillFinanceCharge` e o endpoint `GET /bills` na [OAS])
- **[REAL]** Formato observado numa resposta real de `GET /bills` (só as chaves e o formato das datas/valores; nenhum valor real foi guardado no repositório)
- **[BP]** Fonte secundária, MIT: brunopedrazza/pluggy-mcp-server, `DESIGN.md`. São medições em 3 itens MeuPluggy reais.
- **[INV]** https://docs.pluggy.ai/en/reference/investment/investments-list-by-cursor e https://docs.pluggy.ai/en/docs/products/investments.md (consultados em 05/12/2026).
- **[OFB]** Especificação da API de cartões do Open Finance Brasil: https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/credit-cards/2.3.0.yml
- **[OFB-CC24]** A mesma API na versão 2.4.0-beta.2 (schema `CreditCardAccountsTransaction`, com `billForecastDate`): https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/credit-cards/2.4.0-beta.2.yml
- **[CHG]** Changelog da Pluggy, versões 2026.07 (`billForecastDate` e `billClosingDate` nas transações de cartão) e 2026.09 (`paymentType` e `billPostDate` em `creditCardMetadata`): https://docs.pluggy.ai/en/changelog
- **[OFB-CC23]** A API de cartões na versão 2.3.1, a última estável (schema `CreditCardAccountsTransaction`, campo `payeeMCC`): https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/credit-cards/2.3.1.yml
- **[BCB-SEG]** Banco Central, Doc 6334 ("Elaboração e Remessa de Informações Relativas aos Cartões de Pagamento - Credenciadores", v. 2.1.1), seção 3.11, tabela SEGMENTO (vigente desde 30/09/2023): segmento de cada MCC. Lista não exaustiva. https://www.bcb.gov.br/content/estabilidadefinanceira/arranjos/Elabora%C3%A7%C3%A3o%20e%20Remessa%20de%20Informa%C3%A7%C3%B5es%20Relativas%20aos%20Cart%C3%B5es%20de%20Pagamento%20-%20Credenciadores%20-%20Doc%206334%20-%20v.%202.1.1.pdf
- **[MCC-BAND]** Listas de MCC das bandeiras, usadas para conferir códigos que o BC não lista: Visa Merchant Data Standards Manual (https://usa.visa.com/dam/VCOM/download/merchants/visa-merchant-data-standards-manual.pdf) e Mastercard Quick Reference Booklet (https://www.mastercard.us/content/dam/public/mastercardcom/na/global-site/documents/quick-reference-booklet-merchant.pdf)
- **[OFB-RF]** Especificação da API de renda fixa bancária do Open Finance Brasil: https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/bank-fixed-incomes/1.1.0.yml
- **[RES]** Item resources: https://docs.pluggy.ai/en/reference/items/items-resources (versão 2026.09 da API).
- **[OFB-RES]** Especificação da API Resources do Open Finance Brasil (enums `type` e `status`): https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/resources/3.0.0.yml
- **[LOAN]** Loans: https://docs.pluggy.ai/en/docs/products/loans e https://docs.pluggy.ai/en/reference/loan/loans-list (schema `Loan`, consultados em 08/12/2026).
- **[OFB-LOAN]** Especificações das APIs de empréstimos e financiamentos do Open Finance Brasil: https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/loans/2.5.0.yml (schemas `LoansContract`, `LoansInstalments`, `LoansPayments`, `LoansContractInterestRate`) e https://github.com/OpenBanking-Brasil/openapi/blob/main/swagger-apis/financings/2.4.0.yml (enum `EnumProductSubType`).
- **[INV-TX]** Investment transactions: https://docs.pluggy.ai/en/docs/products/investment-transactions (tipos, `movementType` e `expenses`, consultado em 08/12/2026).
- **[OFB-FUNDS]**, **[OFB-TT]** Especificações de fundos e Tesouro Direto do Open Finance Brasil: https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/funds e https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/treasure-titles
- **[CB]** Fonte secundária, MIT: TrainedLoop/cashbook-mcp, `pluggy/normalize.py`, `classify.py` e `pluggy/client.py`.

## Endpoints usados (somente leitura)

| Chamada | Uso | Fonte |
|---|---|---|
| `POST /auth` `{clientId, clientSecret}` → `{apiKey}` | API key válida por 2 h, enviada no header `X-API-KEY`. `401 CLIENT_KEYS_UNAUTHORIZED` indica credenciais erradas. | [AUTH] |
| `GET /items/{id}` | `connector.name`, `status`, `consentExpiresAt`, `lastUpdatedAt`, `resourcesCollectedAt` | [OAS] `Item`, [MP], [RES] |
| `GET /items/{id}/resources?pageSize=500&page=N` | Produtos que a instituição declarou no consentimento (`type`, `status`). Paginação por página. Conectores sem Open Finance devolvem página vazia. Cada sync substitui a contagem do item; erro diferente de 401/403/429/5xx só gera aviso. | [RES], [OFB-RES] |
| `GET /accounts?itemId=` | Contas do item. A resposta tem `{page, total, totalPages, results}` e o endpoint não documenta parâmetro de página. | [OAS] |
| `GET /v2/transactions?accountId=&dateFrom=` | Transações. Paginação por cursor, até 500 por página. | [BC], [TX] |
| `GET /bills?accountId=&pageSize=500&page=N` | Faturas **fechadas** do cartão. Paginação por página (`page`, `totalPages`); `pageSize` máximo 500. Só chamado para contas `credit_card`. | [OAS], [BILL] |
| `GET /identity?itemId=` | Documento do titular do item (`document`, `documentType`). Só o hash é gravado. Uma vez por item; `404 IDENTITY_NOT_FOUND` = sem identidade. | [OAS], [ID] |
| `GET /loans?itemId=` | Empréstimos, financiamentos, adiantamento a depositante e direitos creditórios (`kind`). A resposta tem `{page, total, totalPages, results}`; o endpoint só documenta `itemId`, então `page` só é mandado se `totalPages` > 1, e a leitura para se a página não trouxer contrato novo. Cada sync substitui os contratos do item; erro diferente de 401/403/429/5xx só gera aviso. | [LOAN], [OFB-LOAN] |
| `GET /v2/investments?itemId=` | Posições de investimento do item. Paginação por cursor (`next`, igual à de transações); não traz as movimentações. Posições com `status = TOTAL_WITHDRAWAL` ficam fora da carteira, mas suas movimentações são lidas. Cada sync substitui a foto do item. | [INV] |
| `GET /investments/{id}/transactions?pageSize=500&page=N` | Movimentações de cada posição, inclusive das resgatadas. Paginação por página (`page`, `totalPages`). A `/v2/investments/{id}/transactions` também responde, mas devolve `400 INVALID_PARAMETERS` com `pageSize` ou `itemId`, por isso usamos a v1. | [INV-TX], [OFB-RF] |

- **v1 `/transactions`:** está deprecated e só funciona até 31/12/2026. Aplicações criadas a partir de 02/06/2026 já recebem `410 Gone` (`ENDPOINT_DEPRECATED`) [BC]. A [BP] mediu o 410 em itens MeuPluggy. Por isso usamos só a `/v2`.
- **Investimentos:** `amount` é o valor bruto (com impostos) e `balance` é o líquido. Pela Open Finance, `amountProfit` e as rentabilidades medidas (`annualRate`, `lastMonthRate`) chegam `null`, porque as especificações só trazem a remuneração contratada (`Remuneration`: indexador, percentual do indexador e taxa pré), nunca a rentabilidade realizada [OFB-RF]. `lastTwelveMonthsRate` veio só em fundos, e é a rentabilidade do fundo, não a do cliente; `rate`, `rateType` e `fixedAnnualRate` são a remuneração contratada. Quando `rate` é `null`, usamos `fixedAnnualRate` (ex.: Tesouro IPCA+) [INV].
- **Carência, impostos, resgate e emissor (migração v23):** campos opcionais de `/v2/investments` [INV], comparados com a API `bank-fixed-incomes` do Open Finance (`1.1.0.yml`, schemas `IdentifyProduct` e `ResponseBankFixedIncomesBalances`) [OFB-RF]. **NÃO VERIFICADO** num sync real.

  | Pluggy | Coluna | O que é | Open Finance |
  |---|---|---|---|
  | `gracePeriodDate` | `grace_period_date` | Fim da carência. Só em renda fixa (CDB, LCI, LCA, CRI, CRA, debênture); `null` nos outros tipos. Antes dele não há resgate antecipado. | `gracePeriodDate` (obrigatório): "data até a qual o cliente não poderá resgatar antecipadamente seu investimento" |
  | `taxes` | `income_tax_cents` | IR informado pela instituição. Em fundos, é o valor provisionado. | `incomeTax` (obrigatório): IR provisionado pela alíquota vigente na data de referência |
  | `taxes2` | `iof_cents` | IOF informado pela instituição. Em fundos, é o valor provisionado. | `financialTransactionTax` (obrigatório): IOF provisionado |
  | `amountWithdrawal` | `withdrawable_cents` | Disponível para resgate: o valor menos o que a instituição informa como bloqueado. **Não** desconta IR nem IOF; o líquido de impostos é o `balance`. | `grossAmount` − `blockedBalance`; a carência não conta como bloqueio |
  | `issuer` | `issuer` | Emissor do ativo (texto livre). Na planilha da B3, coluna "Emissor". | `issuerInstitutionCnpjNumber` (obrigatório) traz só o CNPJ; a Pluggy não documenta campo de CNPJ do emissor |

  O `balance` (já usado como `net_cents`) corresponde ao `netAmount` do Open Finance: o valor depois de IR e IOF.
- **Cursor:** a resposta traz `next`, uma *query string* pronta (`?accountId=…&after=…`) ou `null`. Ela é anexada ao path sem alterações, e o `after` nunca deve ser montado à mão [BC]. O cliente recusa um `next` que aponte para outro host e para se o cursor se repetir.
- **`dateFrom`/`dateTo`:** usam o formato `yyyy-mm-dd`. `dateFrom` não pode ser combinado com `createdAtFrom` [OAS]. O sync pede `dateFrom = hoje − 365 dias` e não manda `dateTo`, para incluir parcelas futuras e agendamentos `PENDING`.
- **Listar itens:** `GET /v2/items` não existe para contas Meu Pluggy, então o usuário informa os itemIds [MP].
- **Refresh:** itens MeuPluggy não aceitam atualização manual nem `PATCH` [MP]. O cliente não tem esse código.
- **Rate limit:** `429` vem com os headers `RateLimit-Reset` e `Retry-After`. O cliente espera o tempo indicado (no máximo 60 s) e tenta de novo até 3 vezes [RL].
- **API key expirada:** a key é renovada sozinha depois de 1h50. **NÃO VERIFICADO:** os docs não dizem qual status uma key expirada devolve. O `401` está documentado como "API key is wrong". Por isso o cliente refaz o `/auth` uma vez ao receber `401` ou `403` e repete a chamada [CB faz o mesmo para 401].

## U4 — Convenção de sinal

**Convenção interna:** `amount_cents` é negativo quando o dinheiro sai (gasto) e positivo quando entra.

| Conta | `amount` da Pluggy | `type` da Pluggy | Fonte |
|---|---|---|---|
| Cartão de crédito | **positivo = compra** (aumenta a fatura), **negativo = pagamento/crédito** | compra = `DEBIT`, pagamento = `CREDIT` | [TX] "Sign Convention for Credit Card Transactions"; [OAS] `type`: "Pluggy normalizes the value so purchases are always `DEBIT` and payments to the card statement are `CREDIT`" |
| Conta corrente | **negativo = saída**, positivo = entrada | saída = `DEBIT`, entrada = `CREDIT` | [OAS] exemplo de `/v2/transactions` (`amount: -212.45`, `type: DEBIT`); [TX] exemplo de saldo de fim do dia; [BP] medido: `BANK DEBIT -1338.00`, `CREDIT DEBIT +188.16` |

O sinal de `amount` da conta corrente só aparece documentado **em exemplos**, não em texto normativo. A [BP] confirmou esse sinal com dados reais.

Regra implementada em `providers/pluggy.py::signed_cents`:

1. **Valor absoluto:** usa `amountInAccountCurrency` quando existe e `amount` quando não existe. O `amount` vem na moeda da compra, por exemplo USD num cartão em BRL [OAS], [BP], [CB].
2. **Sinal:** vem do `type`. `DEBIT` vira negativo e `CREDIT` vira positivo. O `type` é o campo que a OpenAPI documenta como normalizado entre tipos de conta.
3. **Fallback**, quando `type` vem nulo (o campo não está em `required` na OpenAPI): no cartão, o sinal de `amount` é invertido; nas outras contas, é mantido.
4. **Conferência:** quando `type` e o sinal de `amount` discordam, a transação é contada como `sign_mismatch`, e o `grana-mcp sync` mostra o total. **No primeiro sync real, esse número deve ser 0.** Se não for, a regra precisa ser revista.

Os testes estão em `tests/test_pluggy_normalize.py`, e há testes de ponta a ponta em `tests/test_sync.py` e `tests/test_cli.py`.

### Centavos

O JSON é lido com `parse_float=Decimal`, então o valor nunca passa por `float`. A conversão para centavos usa `ROUND_HALF_UP`, porque a Pluggy pode mandar mais de 2 casas decimais (ex.: `2431.5285` [BP]).

### Data

`date` é ISO 8601 em UTC. Para ler no horário do Brasil, a doc manda converter para GMT-3 [TX]. A [BP] mediu que as datas são instantes reais (0 de 1.595 caíam à meia-noite UTC), e 4,3% delas mudam de dia quando convertidas. Por isso `posted_date` é o dia em `America/Sao_Paulo`. Exceção: um valor exatamente à meia-noite UTC é tratado como data de calendário e fica como está, para não cair no dia anterior. Isso segue o `plainDay` da [BP].

## U3 — Campos para identificar cada caso

### Pagamento de fatura de cartão

| Lado | Campo | Valor | Status |
|---|---|---|---|
| Cartão | `operationType` | `PAGAMENTO_FATURA`. Se a instituição não informa o pagamento, a Pluggy cria a transação "Pagamento recebido" com esse valor. | Documentado [TX], [OAS]. **NÃO VERIFICADO para MeuPluggy:** a OpenAPI diz que `operationType` só vem em conectores Open Finance, e o conector MeuPluggy aparece como *Direct* no Dashboard. |
| Cartão | `type` = `CREDIT` (`amount` negativo) | crédito na fatura | Documentado [TX], [OAS]. Estornos também são `CREDIT`, então esse campo sozinho não basta. |
| Conta corrente | `category` | `"Credit card payment"`, subcategoria de *Transfers* | A categoria existe [CAT]. A [BP] e a [CB] (mapa `CATEGORY_KINDS`) encontraram esse valor em dados reais do MeuPluggy. **NÃO VERIFICADO** em Nubank e Itaú especificamente. |
| Conta corrente | `operationType` | Algo como `BOLETO`, `CARTAO` ou `OUTROS` | **NÃO VERIFICADO.** Nenhuma fonte diz qual valor o débito do pagamento de fatura recebe na conta corrente. |
| Ambos | `creditCardMetadata.billId` + valor da fatura (`GET /bills`) | Casar o débito na conta com o total da fatura | `billId` só vem em Open Finance [TX]. A [CB] casa o valor do débito com `bills.totalAmount`. Fica para a Fase 3. O `/bills` é sincronizado desde a Fase 2 (ver "Faturas de cartão"). |

Fase 3 (implementado, ver "Limpeza (dedupe)" abaixo): débito em conta com `category == "Credit card payment"`, `operationType == PAGAMENTO_FATURA` ou descrição de pagamento de fatura só sai do gasto se o cartão pago parecer sincronizado (crédito de pagamento no cartão ou pagamento de fatura fechada com o mesmo valor ±1 centavo e até 3 dias, ou um cartão no mesmo item). O caso Itaú dos testes é sintético; validar com dados reais.

### Contraparte de Pix/TED (CPF/CNPJ)

- **Campos:** `paymentData.payer` e `paymentData.receiver` → `documentNumber` = `{type: "CPF"|"CNPJ", value: "<formatado>"}` [OAS] `Document`, [TX]. Também há `paymentData.paymentMethod` (`PIX`, `TED`, `DOC`, `BOLETO`), e `operationType` traz `PIX`, `TED`, `TRANSFERENCIA_MESMA_INSTITUICAO` e outros [TX].
- **Qual lado é a contraparte:** em saída, o `receiver`; em entrada, o `payer`. Segue a [CB] (`normalize.py`); a doc oficial não diz isso explicitamente.
- **Cobertura:** o Pix tem cobertura 🟢 (>90%) no Nubank (612) e no Itaú (601) via Open Finance [PD]. **NÃO VERIFICADO** se o conector MeuPluggy repassa `paymentData`. A [BP] viu `paymentData` em 595 transações MeuPluggy, o que é um bom sinal.
- **Armazenamento:** só os dígitos, e só se forem 11 (CPF) ou 14 (CNPJ). Valores mascarados (`***`) são descartados. O que fica gravado é `SHA-256(sal_local + dígitos)` em `counterpart_doc_hash`. O sal fica em `<data dir>/salt`, com permissão 0600.

### Parcelas

- **Campos:** `creditCardMetadata.installmentNumber` e `creditCardMetadata.totalInstallments` [TX], [OAS]. Também há `purchaseDate` e `paymentType` (`SINGLE` | `INSTALLMENT`, só Open Finance) [OAS]. `totalAmount` só vem em conectores diretos [TX].
- **Comportamento:** cada banco publica as parcelas de um jeito (todas de uma vez ou mês a mês). As parcelas futuras podem vir `PENDING` e com data futura [INST], [TX]. Para o U5 (parcela no mês em que é cobrada), usamos o `date` de cada parcela.

### Cartões adicionais

- **Campo:** `creditCardMetadata.cardNumber`, "o número do cartão associado à transação", que "pode ser diferente do da conta se a compra foi feita com um cartão adicional ou virtual" [TX]. O exemplo da documentação é `"1234"`.
- **Armazenamento:** só os 4 últimos dígitos, em `transactions.card_number`. O resto é descartado.
- **Uso:** `grana-mcp card assign <final> <pessoa>` grava o dono do cartão em `card_owners`. A pessoa de uma compra é o dono do cartão; sem atribuição, vale o dono da conta.
- **Na Open Finance:** a API de cartões do Open Finance Brasil (`credit-cards-accounts`, schema `CreditCardAccountsTransaction`) tem `identificationNumber` **obrigatório** em cada transação: os 4 últimos dígitos do cartão para pessoa física, ou um identificador para pessoa jurídica [OFB]. A conta também lista os cartões em `paymentMethod` (`identificationNumber`, `isMultipleCreditCard`). Numa conexão Meu Pluggy real, o `cardNumber` veio preenchido em todas as transações do cartão, com finais diferentes para o titular, os adicionais e os cartões virtuais. Se algum banco não mandar, `card list` fica vazio e tudo continua com o dono da conta.

### Categoria da Pluggy

- **Campos:** `category` (texto em **inglês**, ex.: `Groceries`, `Credit card payment`, `Same person transfer`) e `categoryId` [OAS], [CAT]. A tradução PT fica em `GET /categories` → `descriptionTranslated` [CAT], mas não é usada na Fase 1.
- **Disponibilidade:** a doc diz que `category` "requires Pro subscription" [TX]. A [BP] encontrou categorias preenchidas em itens MeuPluggy. **NÃO VERIFICADO** na conta deste projeto.
- `merchant` (`name`, `cnpj`, `category`) também exige Pro [TX]. Gravamos `merchant.name` quando ele vem.

### MCC das compras no cartão

| Interno | Pluggy | Open Finance | Observação |
|---|---|---|---|
| `transactions.mcc` (migração v25) | `creditCardMetadata.payeeMCC`, "merchant category code of the payee", sem marca de Pro nem de "só Open Finance" [TX] | `CreditCardAccountsTransaction.payeeMCC`, número inteiro, opcional (fora do `required`) [OFB-CC23], igual na 2.4.0-beta.2 [OFB-CC24] | Numa conexão Meu Pluggy real, veio em quase todas as compras de um cartão, como número de 4 dígitos. Contas correntes não trazem. `merchant` veio vazio. Aceitamos número ou texto; fora de 1 a 9999 vira nulo. |

- **Uso:** depois das regras do usuário e das embutidas e antes da categoria da Pluggy (ver `pipeline/categorize.py`). A tabela [mcc_br.toml](../src/grana_mcp/rules/mcc_br.toml) parte dos 28 segmentos do Banco Central [BCB-SEG], dá uma categoria do grana a cada segmento e ajusta códigos cujo segmento não serve para gasto pessoal (internet está em "Eletrônicos", pedágio em "Comércio e serviços em geral"). Códigos que o BC não lista, como táxi (4121), foram conferidos nas listas das bandeiras [MCC-BAND]. Segmentos vagos ("Outros", "Serviços Financeiros") não decidem nada.
- **Regra do usuário:** `match_type` `mcc` com um código (`5812`) ou faixa (`5811-5814`) vence tudo, como as outras regras do usuário. `find_transactions` mostra o MCC e o segmento do BC de cada compra.
- **Por que não a ISO 18245 direto:** a norma é vendida pela ISO. As bibliotecas abertas (`iso18245` no PyPI, `greggles/mcc-codes`) só trazem descrições em inglês, sem agrupar por tipo de gasto.

## Outros campos gravados

| Interno | Pluggy | Fonte |
|---|---|---|
| `items.consent_expires_at` | `Item.consentExpiresAt`. A autorização Meu Pluggy dura 1 ano. Quando expira, as leituras voltam vazias e o `status` do item pode continuar `UPDATED`. | [MP], [OAS] |
| `items.status` | `Item.status` | [OAS] |
| `items.resources_collected_at` (migração v26) | `Item.resourcesCollectedAt`. Lista vazia com essa data preenchida = a instituição não declarou nada; com `null` = a lista nunca foi obtida. | [RES] |
| `item_resources` (migração v26) | `results[].type` e `results[].status`, contados por item. O `resourceId` não é gravado: na Open Finance ele é o `accountId`/`investmentId` da instituição [OFB-RES], e numa conexão Meu Pluggy real não bateu com nenhum id ou campo de `/accounts` e `/v2/investments`. | [RES], [OFB-RES] |
| `accounts.kind` | `subtype` `CHECKING_ACCOUNT`→`checking`, `CREDIT_CARD`→`credit_card`, `SAVINGS_ACCOUNT`→`other` | [OAS] `Account` |
| `accounts.number_masked` | Últimos 4 caracteres de `number`. No cartão, `number` já vem só com os 4 finais. | [OAS] |
| `transactions.description_raw` | `descriptionRaw` se não for nulo; senão `description` | [OAS] |
| `transactions.status` | `POSTED` / `PENDING` | [OAS] |
| `transactions.operation_type` | `operationType` (só Open Finance) | [OAS] |
| `transactions.counterpart_doc_type` | `CPF` (11 dígitos) ou `CNPJ` (14) do documento da contraparte, derivado do tamanho. Não é sensível e serve para mascarar pessoas físicas no MCP. (Migração v2.) | derivado |

## Empréstimos e financiamentos (`GET /loans`)

Tabelas `loans` e `loan_payments` (migração v27), lidas pela ferramenta `loans`. O endpoint responde em conexões Meu Pluggy mesmo sem `LOANS` em `Item.products`; o que vem depende de a instituição liberar `LOAN`/`FINANCING` no consentimento (veja `status`). `contractNumber` e `ipocCode` identificam o contrato e **não** são lidos nem gravados.

| Pluggy | Coluna | O que é | Open Finance |
|---|---|---|---|
| `kind` | `kind` | `LOAN`, `FINANCING`, `UNARRANGED_ACCOUNT_OVERDRAFT`, `INVOICE_FINANCING` | uma API por tipo |
| `type` | `type` | Modalidade, no enum do Open Finance (`CHEQUE_ESPECIAL`, `CREDITO_PESSOAL_COM_CONSIGNACAO`, `AQUISICAO_BENS_VEICULOS_AUTOMOTORES`, `FINANCIAMENTO_HABITACIONAL_SFH` etc.) | `productSubType` (obrigatório) |
| `productName` | `product_name` | Nome comercial | `productName` (obrigatório) |
| `contractAmount` | `contract_cents` | Valor contratado | `contractAmount` (obrigatório) |
| `payments.contractOutstandingBalance` | `outstanding_cents` | Saldo devedor: o valor para quitar hoje | `LoansPayments.contractOutstandingBalance` (obrigatório): "valor necessário para o cliente liquidar a dívida" |
| `CET` | `cet` | Custo efetivo total anual, como fração (`0.29` = 29% a.a.). Passa de 1 quando o CET anual passa de 100% (ex.: cheque especial) | `CET` (obrigatório): taxa percentual anual, `'0.290000'` no exemplo |
| `interestRates[]` | `interest_rates` (JSON) | `taxType` (nominal/efetiva), `taxPeriodicity` (`MONTHLY`/`YEARLY`), `calculation` (`21/252`, `30/360`, `30/365`), indexador (`referentialRateIndexerType`/`SubType`, ex.: `POS_FIXADO`/`TR_TBF`) e as taxas `preFixedRate`/`postFixedRate`, como fração | `LoansContractInterestRate` |
| `amortizationScheduled` | `amortization` | `SAC`, `PRICE`, `SAM`, `WITHOUT_AMORTIZATION_SYSTEM`, `OTHERS` | `amortizationScheduled` (obrigatório) |
| `installments.totalNumberOfInstallments`, `paidInstallments`, `dueInstallments`, `pastDueInstallments`, `contractRemainingNumber`, `typeContractRemaining` | `installments_*`, `remaining`, `remaining_unit` | Prazo total, parcelas pagas, a vencer e vencidas, e prazo restante na unidade de `typeContractRemaining` (`DAY`, `WEEK`, `MONTH`, `YEAR`; a Pluggy traduz o `DIA`/`MES` do Open Finance) | `LoansInstalments` |
| `dueDate`, `contractDate`, `firstInstallmentDueDate` | `due_date`, `contract_date`, `first_installment_due_date` | Vencimento final, data da contratação e da primeira parcela | `dueDate`, `contractDate`, `firstInstalmentDueDate` |
| `hasInsuranceContracted`, `warranties[].type` | `has_insurance`, `warranties` | Seguro contratado e tipo das garantias (ex.: `ALIENACAO_FIDUCIARIA`) | `LoansWarranties` |
| `payments.releases[]` | `loan_payments` | Pagamentos: `paidDate`, `paidAmount`, `isOverParcelPayment` (pagamento fora das parcelas, como amortização extra) | `LoansReleases`: "pagamentos realizados no período" |
| `date` | `as_of` | Data da informação | — |

Formato observado numa conexão Meu Pluggy real (só chaves e formatos; nenhum valor guardado):

- `totalRemainingAmount`, `nextInstallmentAmount` e `payments.contractOutstandingBalanceUpdatedAt` vieram `null`. O Open Finance só obriga os dois primeiros para crédito pessoal (`CREDITO_PESSOAL_CLEAN`). Por isso o saldo devedor sai de `contractOutstandingBalance` e a ferramenta mostra a mediana dos 3 últimos pagamentos regulares (`recent_installment`), que não é a próxima parcela.
- Taxas vieram como fração (`< 1`); o CET também, e passou de 1 num cheque especial.
- `paidDate` vem com hora (ISO completo) e as `releases` não vêm em ordem: o cliente guarda só a data e ordena.
- O número de `releases` não bate com `paidInstallments` (as `releases` são as do período), mas `paidInstallments + contractRemainingNumber = totalNumberOfInstallments` e `dueInstallments = contractRemainingNumber`. As parcelas restantes saem de `contractRemainingNumber`.
- No cheque especial, as contagens vêm em `DAY` e não fecham entre si. A ferramenta não mostra parcelas para cheque especial, conta garantida e capital de giro rotativo.

## Movimentações de investimentos (`GET /investments/{id}/transactions`)

Tabela `investment_transactions` (migração v28), lida pela ferramenta `investment_transactions`. A Open Finance só expõe os últimos 12 meses (`bank-fixed-incomes`: "movimentações históricas (últimos 12 meses)") [OFB-RF]. Por isso o sync faz upsert e só apaga linhas a partir da data mais antiga que a Pluggy devolveu: o que já saiu da janela fica guardado e o histórico cresce a cada sync.

| Pluggy | Coluna | O que é | Open Finance |
|---|---|---|---|
| `type` | `type` | `BUY`, `SELL`, `TAX`, `TRANSFER`, `INTEREST`, `AMORTIZATION` | `transactionType` (`APLICACAO`, `RESGATE`, `VENCIMENTO`, `PAGAMENTO_JUROS`, `AMORTIZACAO`, `TRANSFERENCIA_*`...) |
| `description` ou `movementType` | `direction` (`in`/`out`) | Dinheiro entrando ou saindo da posição. `ENTRADA`/`SAIDA` em `description` vence `type`; senão `movementType` (`CREDIT`/`DEBIT`); senão o tipo | `type` (`ENTRADA`/`SAIDA`, obrigatório) |
| `date` | `date` | Data da movimentação (fuso de São Paulo) | `transactionDate` |
| `amount` | `amount_cents` | Valor bruto | `transactionGrossValue` |
| `netAmount` | `net_cents` | Valor líquido (bruto − IR − IOF); às vezes `null` | `transactionNetValue` |
| `expenses.incomeTax` + `expenses.other` | `income_tax_cents` | IR retido. A Pluggy diz que `other` nunca se sobrepõe a `incomeTax` | `incomeTax` (obrigatório na `SAIDA` quando se aplica) |
| `expenses.iof` | `iof_cents` | IOF retido | `financialTransactionTax` |
| demais `expenses` (corretagem, liquidação, custódia...) | `fees_cents` | Só vêm com nota de corretagem | — |
| `quantity` | `quantity` | Quantidade de títulos ou cotas | `transactionQuantity` |
| `name`, `type`, `subtype`, `status`, `purchaseDate` do investimento | `investment_*`, `purchase_date` | Copiados da posição, para que as resgatadas apareçam com nome. `purchaseDate` `0001-01-01` vira `null` | — |

`value` (preço unitário), `tradeDate`, `brokerageNumber`, `agreedRate`, `indexerPercentage` e `priceFactor` não são lidos.

Formato observado numa conexão Meu Pluggy real (só chaves, tipos e contagens; nenhum valor guardado):

- Só vieram `BUY` (com `movementType` `CREDIT`) e `SELL` (`DEBIT`). Nenhuma posição passou de uma página.
- CDBs comprados há mais de 12 meses vêm sem nenhuma movimentação; nos comprados dentro da janela, a soma das aplicações bate com `amountOriginal`.
- `expenses.incomeTax` vem preenchido nos resgates de CDB e de fundos; `iof` veio sempre `0` ou `null`. `netAmount` = `amount` − IR − IOF quando preenchido.
- Fundos: `description` traz `ENTRADA`/`SAIDA`. Houve `BUY` com `SAIDA` e IR, todos na mesma data de fim de novembro (provavelmente come-cotas), e `SELL` com valor `0`. A ferramenta mostra o primeiro caso como "retenção de imposto" e não calcula rendimento de fundos.
- Tesouro: posições resgatadas só com aplicações (sem o resgate) e `issueDate`/`purchaseDate` `0001-01-01`.

O rendimento (`returns`) só é calculado para renda fixa com o histórico completo, isto é, quando a primeira aplicação guardada é da data da compra ou anterior: saldo atual (bruto e líquido, do `/v2/investments`) + resgates − aplicações. Posições resgatadas precisam ter ao menos um resgate. É um retorno simples, sem ponderar as datas.

## Faturas de cartão (`GET /bills`)

Tabelas `bills` e `bill_payments` (migração v2). Upsert pelo `id` da fatura; os pagamentos de cada fatura são substituídos quando algo muda. Um sync repetido não duplica nada.

| Interno | Pluggy | Status |
|---|---|---|
| `bills.id` | `id` | Documentado [OAS], [BILL]; observado [REAL] |
| `bills.due_date` | `dueDate` (só a data) | Documentado e obrigatório [OAS], [BILL]; observado [REAL] |
| `bills.closing_date` | `billClosingDate` (só a data; pode ser `null`) | Está na [OAS] (`string \| null`) e foi observado [REAL], mas **não aparece na tabela da página [BILL]**. Tratado como opcional. |
| `bills.total_cents` | `totalAmount`, arredondado half-up para centavos | Documentado [OAS], [BILL]. Veio com até 4 casas decimais [REAL]. |
| `bills.currency` | `totalAmountCurrencyCode` | Documentado [OAS], [BILL] |
| `bills.minimum_payment_cents` | `minimumPaymentAmount` | Opcional [BILL] |
| `bills.allows_installments` | `allowsInstallments` | Opcional [BILL] |
| `bill_payments.payment_date` / `amount_cents` | `payments[].paymentDate` / `amount` | Documentado [OAS], [BILL]; observado [REAL] |
| `bill_payments.value_type` / `payment_mode` | `payments[].valueType` / `paymentMode` | Documentado [OAS], [BILL]. **NÃO VERIFICADO** se o MeuPluggy preenche (a [REAL] só confirmou `paymentDate` e `amount`). |
| (não gravado) | `financeCharges[]` | A [BILL] avisa que é informativo: linhas `OTHER` podem ser agregados e os encargos também aparecem como transações. Não usamos. |
| (não gravado) | `createdAt`, `updatedAt` | Vieram na [REAL]; **não estão** no schema `Bill` da [OAS]. |

- **Datas:** vêm como meia-noite UTC (`2026-11-01T00:00:00.000Z` [REAL]; `2023-07-20T00:00:00` nos exemplos da [OAS]). São datas de calendário, então guardamos os 10 primeiros caracteres, sem converter fuso.
- **Só faturas fechadas.** A fatura aberta não vem do `/bills`; ela é calculada localmente (`analytics/card_bill.py`).
- **Faturas a vencer:** o `board` lista as faturas fechadas com vencimento nos próximos 10 dias, com o total, o pagamento mínimo, o que já foi pago (`payments[]`), o que falta e as compras por pessoa (transações com o `bill_id` da fatura).
- **Cobertura:** a [BILL] diz que o Bill é obrigatório em conexões Open Finance *Regulado* e, em conexões *Direct*, só vem para Inter PF e Itaú Cartões. **NÃO VERIFICADO** como o conector MeuPluggy se encaixa; na conta do primeiro usuário, o Nubank devolveu faturas [REAL]. Se o `/bills` responder 4xx (fora 401/403/429), o sync segue e mostra um aviso.

### Mês da fatura de cada compra

| Interno | Pluggy | Open Finance | Status |
|---|---|---|---|
| `transactions.bill_month` | `creditCardMetadata.billForecastDate` (`AAAA-MM`) [CHG] | `CreditCardAccountsTransaction.billForecastDate`, obrigatório: "mês e ano em que a transação/parcela será faturada, podendo ser uma fatura aberta, futura ou fechada" [OFB-CC24] | Numa conexão Meu Pluggy real, veio em `creditCardMetadata`, no formato `AAAA-MM`, em todas as transações do cartão, mas não identifica a fatura: uma mesma fatura fechada tinha compras com dois meses diferentes. Gravado; não é usado. |
| `transactions.bill_id` | `creditCardMetadata.billId` [TX] | `billId`: a fatura onde a transação consta, "apenas para casos de transação em fatura fechada" [OFB-CC24] | Veio só nas transações de faturas fechadas, com o mesmo `id` do `GET /bills`. É o que separa a fatura aberta. |
| (não gravado) | `creditCardMetadata.billPostDate` (`AAAA-MM-DD`) [CHG] | `billPostDate`: data em que a transação entrou na fatura; `0001-01-01` enquanto não entrou [OFB-CC24] | Veio em todas as transações; não é usado. |
| (não gravado) | `billClosingDate` na transação [CHG] | Não existe na transação, só na fatura | **Não veio** nas transações da conexão real. Não é usado. |

- `billForecastDate` entrou na especificação na versão 2.4.0-beta.2 e não existe na 2.3.1, a última estável. A Pluggy diz que segue a especificação do Open Finance [CHG], mas a documentação dela não explica de onde vem o mês quando a instituição ainda não o manda.
- O changelog avisa que esses campos só vêm em conexões criadas depois da implementação e não são retroativos [CHG]. Sem `billId`, a fatura aberta continua estimada pelas datas.
- `bill_month` ignora valores fora de `AAAA-MM` e anos antes de 2000 (datas fictícias).

### Fatura aberta

Implementada em `analytics/card_bill.py` (funções puras, testes em `tests/test_card_bill.py`).

**Pelas compras já faturadas (`method: "bill_id"`).** Quando alguma transação do cartão tem `bill_id`, o banco está marcando quais compras já estão numa fatura fechada. A fatura aberta são as transações **sem** `bill_id` do último fechamento até a véspera do próximo, estimado como o último fechamento mais um mês. Parcelas com data futura nesse intervalo entram; as seguintes saem agrupadas pelo mês da data. Isso também resolve as compras do dia do fechamento: se não estão na fatura que fechou, estão na aberta. O pagamento da fatura anterior é procurado como no passo 3 abaixo, mesmo que o banco o liste na fatura anterior, e fica de fora. Como no padrão B da Pluggy [INST] cada parcela só chega quando a fatura dela fecha, a próxima parcela de cada compra parcelada da fatura anterior (`installmentNumber` < `totalInstallments`, data dentro do ciclo dela) entra como **prevista**, com o mesmo valor, a menos que ela já tenha chegado sem `bill_id`. As parcelas seguintes vão para as agendadas, uma por mês de fechamento. Veja [open-finance.md](open-finance.md#parcelas-e-fatura-aberta-especificação--pluggy--o-que-chega). Compras sem `bill_id` com data antes do fechamento ficam de fora e são contadas em `caveats`: numa conexão real, era a cópia pendente de uma compra já lançada na fatura fechada. Se a fatura anterior ainda não venceu e não aparece paga, `caveats` diz isso em vez de acusar pagamento não encontrado. `items=true` lista as compras.

**Por que não o `bill_month`.** Numa conexão real, uma mesma fatura fechada tinha compras com `billForecastDate` de dois meses diferentes, e as compras da fatura aberta tinham o mesmo mês das últimas da fatura fechada. O campo fica gravado, mas não decide a fatura.

**Estimativa pelas datas.** Regra validada pelo usuário contra o app do banco:

1. Fechamento usado = `billClosingDate` da última fatura fechada (≤ hoje).
2. Compras = débitos do cartão com `fechamento ≤ data ≤ hoje`. O dia do fechamento entra: parcelas datadas no dia do fechamento já são da fatura nova.
3. Créditos = créditos do cartão com `fechamento < data ≤ hoje`, **menos um**: o primeiro cujo valor é igual ao `totalAmount` da fatura anterior (±1 centavo), que é o pagamento dela. Os demais são antecipações (`operationType = PAGAMENTO_FATURA` ou categoria `Credit card payment`) ou outros créditos (estornos).
4. Estimativa = compras − antecipações − outros créditos. Débitos com data futura são parcelas já agendadas e saem agrupados por mês.
5. **Ressalva conhecida:** compras "NuPay" do Nubank podem não aparecer como transações do Open Finance (existe uma linha de crédito "Limite Nupay" separada no `creditData` da conta). Isso aparece em `caveats`, sem correção.

## IDs que mudam (importante para não contar em dobro)

Quando a fatura fecha, a Pluggy pode **apagar uma transação de cartão e criá-la de novo com outro `id`**, e nada liga o id antigo ao novo [CYC]. Os webhooks resolvem isso, mas não os usamos (o MCP é só local). Por isso o sync relê a janela inteira de cada conta e **apaga as linhas locais daquela conta que a Pluggy não devolveu mais** (`n_deleted` em `sync_runs`). Duas proteções evitam apagar dados por engano:

- Se a leitura de uma conta vier vazia, nada é apagado e aparece um aviso. É o que acontece quando a autorização expira [MP].
- Se `consentExpiresAt` já passou, nada é apagado.

Reconectar um banco cria um **item novo, com ids novos** [TX], [MP]. Para deduplicar entre itens, `providerId` é o id estável (só Open Finance) [CYC]. Isso fica para a Fase 3.


## Identidade do titular (`GET /identity`) — Fase 3

- **Endpoint:** `GET /identity?itemId=<uuid>` → `IdentityResponse`. Respostas documentadas: `200`, `400` (itemId inválido), `404` (`IDENTITY_NOT_FOUND`) e `500` [OAS].
- **Campos lidos:** só `document` ("Primary document that identifies the owner"; no exemplo vem formatado `123.456.789-00` e, no exemplo Open Finance, só dígitos) e `documentType` (`CPF`/`CNPJ`) [OAS], [ID]. O modelo pydantic do cliente declara só esses dois campos; nome, endereços, telefones, e-mails, `relations` etc. são ignorados na leitura e **nunca** gravados nem logados.
- **Gravação:** `document` → dígitos (11 ou 14; mascarado é descartado) → `SHA-256(sal + dígitos)` em `item_identities.doc_hash` e em `household_docs` (`source='identity'`). Se todas as contas do item tiverem o mesmo dono, o hash é ligado a essa pessoa.
- **Cobertura:** a tabela de conectores marca **Identity 🟢 para o MeuPluggy** [ID]. A página de cobertura por campo **não lista o MeuPluggy**, então **NÃO VERIFICADO** se `document` vem preenchido. Por isso o uso é "melhor esforço": `404` é silencioso, outros erros (exceto `401`) só geram aviso, e `grana-mcp sync --no-identity` desliga a chamada.
- **Frequência:** só é chamado para itens que ainda não têm documento aprendido.

## Limpeza (dedupe) — Fase 3

Implementada em `pipeline/dedupe.py`; roda no fim de todo `sync` e no `grana-mcp reprocess`. Usa estes campos já gravados:

| Uso | Campo | Valores | Fonte |
|---|---|---|---|
| Pagamento de fatura (cartão) | `operationType` | `PAGAMENTO_FATURA` (inclusive o "Pagamento recebido" criado pela Pluggy) | [TX], [OAS] |
| Pagamento de fatura (conta) | `category` / descrição | `Credit card payment` (subcategoria de *Transfers*) ou descrição tipo "Pagamento de fatura", "PAGTO FATURA" | [CAT]; descrição observada em dados reais (Nubank) |
| Estorno | `operationType` | `ESTORNO` (cartão) | [TX] |
| Transferência | `operationType` | `PIX`, `TED`, `DOC`, `TRANSFERENCIA_MESMA_INSTITUICAO` (conta) | [TX] |
| Transferência | `category` | árvore *Transfers*, *Same person transfer*, *Third-party transfers* | [CAT] |
| Investimento | `operationType` | `RESGATE_APLIC_FINANCEIRA`. **Não existe** `APLICACAO_*` no enum documentado da conta (`TED DOC PIX TRANSFERENCIA_MESMA_INSTITUICAO BOLETO CONVENIO_ARRECADACAO PACOTE_TARIFA_SERVICOS TARIFA_SERVICOS_AVULSOS FOLHA_PAGAMENTO DEPOSITO SAQUE CARTAO ENCARGOS_JUROS_CHEQUE_ESPECIAL RENDIMENTO_APLIC_FINANCEIRA PORTABILIDADE_SALARIO RESGATE_APLIC_FINANCEIRA OPERACAO_CREDITO OUTROS`). Nos dados reais do Nubank, a *aplicação* RDB também vem como `RESGATE_APLIC_FINANCEIRA`. `RENDIMENTO_APLIC_FINANCEIRA` é rendimento (crédito) e não é marcado. | [TX] |
| Investimento | `category` | `Investments` e as filhas `Automatic investment`, `Fixed income`, `Mutual funds`, `Variable income`, `Pension` (ficam de fora `Margin` e `Proceeds interests and dividends`). A `Investments` genérica **não vale** quando o `operationType` é de pagamento (`PIX`, `TED`, `DOC`, `CARTAO`, `BOLETO`, `TRANSFERENCIA_*`, `PAGAMENTO_*`), a menos que a descrição seja de aplicação/resgate, porque a Pluggy às vezes marca assim Pix para gateway de pagamento e compra no débito. Na categorização, essas categorias viram "Investimentos" e `Credit card payment` vira "Pagamento de fatura". | [CAT] |
| Transferência interna | `paymentData` → `counterpart_doc_hash` | hash comparado com `household_docs` | [OAS], [PD] |

Colunas novas (migração v3): `transactions.excluded_pair_id` (a outra ponta do par), `transactions.review_flag` (`unmatched_bill_payment` | `unmatched_refund`), `accounts.owner_person_id`, tabelas `people` e `item_identities`; `household_docs` passou a ter `person_id`, `source` e `created_at`; `excluded_reason` aceita `investment`.
