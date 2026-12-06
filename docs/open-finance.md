# Referências do Open Finance Brasil

A Pluggy repassa dados do Open Finance Brasil. Para saber o que um campo significa e se o banco é obrigado a enviá-lo, a fonte é a especificação oficial. Para saber se o campo chega até nós, a fonte é a doc da Pluggy ([docs/pluggy-mapping.md](pluggy-mapping.md)) e o primeiro sync real. Consulte as duas antes de usar um campo novo.

Fontes (consultadas em 06/12/2026):

- **[OFB]** Área do Desenvolvedor: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/overview
- **[OFB-SPEC]** Especificações de APIs: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17367659/Especifica+es+de+APIs
- **[OFB-DC]** Dados Cadastrais e Transacionais (Fase 2): https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17369300/Dados+Cadastrais+e+Transacionais+-+DC
- **[OFB-CC]** API Cartão de Crédito: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17370864/DC+API+-+Cart+o+de+Cr+dito
- **[OFB-CONTAS]** API Contas: https://openfinancebrasil.atlassian.net/wiki/spaces/OF/pages/17371726/DC+API+-+Contas
- **[OFB-OAS]** OpenAPI oficial (um YAML por API e versão em `swagger-apis/`): https://github.com/OpenBanking-Brasil/openapi
  - Cartão de crédito: https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/credit-cards
  - Contas: https://github.com/OpenBanking-Brasil/openapi/tree/main/swagger-apis/accounts

O portal e o repositório nem sempre estão na mesma versão. Em 06/12/2026, o portal anunciava a API Cartão de Crédito v2.4.0, mas o repositório só tinha até a `2.4.0-beta.2`. Ao citar um campo, cite também a versão.

## Campos já conferidos

| Campo Open Finance | Campo Pluggy | Obrigatório? | Fonte | Observado |
|---|---|---|---|---|
| `CreditCardAccountsTransaction.identificationNumber`: os 4 últimos dígitos do cartão (PF); na PJ, um identificador | `creditCardMetadata.cardNumber` | Sim, está no `required` | [OFB-OAS] `credit-cards/2.4.0-beta.2.yml` | Em 06/12/2026 o conector MeuPluggy (cartão XP) preencheu o campo em 100% das transações dos últimos 90 dias, com um final diferente para cada cartão adicional. |
