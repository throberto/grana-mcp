"""Provider-agnostic models and the ``Provider`` protocol.

Every provider returns data already normalized to the internal conventions:

* money is ``int`` cents;
* ``amount_cents`` is negative for money leaving the account / spending on a card,
  positive for money coming in (salary, refunds, card bill payment received);
* ``posted_date`` is a calendar date in ``America/Sao_Paulo``.

Providers are read-only by contract: there is no method that changes anything
at the data source.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

AccountKind = Literal["checking", "credit_card", "other"]


@dataclass(frozen=True, slots=True)
class Item:
    id: str
    connector_name: str | None
    status: str | None
    consent_expires_at: datetime | None
    last_updated_at: datetime | None
    resources_collected_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Resource:
    """A product the institution declared for the consent (Open Finance Resources API).

    ``type``: ACCOUNT, CREDIT_CARD_ACCOUNT, LOAN, FINANCING, UNARRANGED_ACCOUNT_OVERDRAFT,
    INVOICE_FINANCING, BANK_FIXED_INCOME, CREDIT_FIXED_INCOME, VARIABLE_INCOME,
    TREASURE_TITLE, FUND, EXCHANGE. ``status``: AVAILABLE, UNAVAILABLE,
    TEMPORARILY_UNAVAILABLE, PENDING_AUTHORISATION.
    """

    type: str
    status: str


@dataclass(frozen=True, slots=True)
class Account:
    id: str
    item_id: str
    kind: AccountKind
    name: str
    number_masked: str | None
    currency: str
    balance_cents: int | None = None
    credit_limit_cents: int | None = None
    available_credit_cents: int | None = None
    institution: str | None = None
    balance_as_of: str | None = None


@dataclass(frozen=True, slots=True)
class Transaction:
    id: str
    account_id: str
    posted_date: date
    amount_cents: int
    status: str | None
    description_raw: str
    merchant: str | None
    provider_category: str | None
    operation_type: str | None
    installment_number: int | None
    installment_total: int | None
    # Raw CPF/CNPJ digits of the counterpart, kept in memory only. The store
    # hashes it (salted SHA-256) before anything is written to disk.
    counterpart_doc: str | None
    # True when the provider's own direction flag disagreed with the sign rule.
    sign_mismatch: bool = False
    card_number: str | None = None
    # Month the bank says the transaction is billed in ("YYYY-MM") and the closed
    # bill it is on, when it is on one.
    bill_month: str | None = None
    bill_id: str | None = None
    mcc: int | None = None


@dataclass(frozen=True, slots=True)
class BillPayment:
    """A payment recorded on a closed bill. ``amount_cents`` is positive."""

    payment_date: date | None
    amount_cents: int
    value_type: str | None
    payment_mode: str | None


@dataclass(frozen=True, slots=True)
class Bill:
    """A closed credit card bill (fatura). Amounts are positive cents.

    Dates are calendar dates as sent by the provider (no timezone conversion).
    """

    id: str
    account_id: str
    due_date: date
    closing_date: date | None
    total_cents: int
    currency: str
    minimum_payment_cents: int | None
    allows_installments: bool | None
    payments: tuple[BillPayment, ...] = ()


@dataclass(frozen=True, slots=True)
class Investment:
    """A position at ``as_of`` (a snapshot, not a movement). Money is cents.

    ``gross_cents`` is the value before taxes (Pluggy ``amount``, B3 "Valor
    Atualizado"); ``net_cents`` is after fees and taxes (Pluggy ``balance``).
    ``withdrawable_cents`` is the gross value minus blocked amounts (Pluggy
    ``amountWithdrawal``); the grace period does not count as blocked.
    Through Open Finance, measured returns are not sent, only the contracted
    ``rate``/``rate_type`` of fixed income.
    """

    id: str
    source: Literal["pluggy", "b3"]
    type: str | None  # Pluggy types: FIXED_INCOME, MUTUAL_FUND, EQUITY, ETF, SECURITY, COE, OTHER
    subtype: str | None
    name: str
    code: str | None
    institution: str | None
    quantity: float | None
    gross_cents: int | None
    net_cents: int | None
    invested_cents: int | None
    rate: float | None
    rate_type: str | None
    due_date: date | None
    as_of: date | None
    grace_period_date: date | None = None
    income_tax_cents: int | None = None
    iof_cents: int | None = None
    withdrawable_cents: int | None = None
    issuer: str | None = None


class Provider(Protocol):
    """Read-only access to one data source."""

    def get_item(self, item_id: str) -> Item: ...

    def list_items(self, item_ids: list[str]) -> list[Item]: ...

    def list_accounts(self, item_id: str) -> list[Account]: ...

    def list_transactions(
        self, account: Account, date_from: date, date_to: date | None = None
    ) -> Iterator[Transaction]: ...

    def list_bills(self, account: Account) -> list[Bill]: ...

    def list_investments(self, item_id: str) -> list[Investment]: ...

    def list_resources(self, item_id: str) -> list[Resource]: ...

    def get_identity_document(self, item_id: str) -> str | None:
        """Digits of the item holder's CPF/CNPJ, or None when unavailable. Kept in
        memory only; the store hashes it. No other identity data is returned."""
        ...
