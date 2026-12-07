"""U4 (sign convention), dates, documents and account mapping."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from grana_mcp.providers.base import AccountKind
from grana_mcp.providers.pluggy import (
    _RawInvestment,
    account_kind,
    bill_month,
    document_digits,
    mask_number,
    mcc_code,
    normalize_investment,
    posted_date,
    signed_cents,
)
from tests.fakes import load


@pytest.mark.parametrize(
    ("amount", "type_", "kind", "expected"),
    [
        # Checking account: amount is negative for outflows (API examples).
        ("-150.25", "DEBIT", "checking", -15025),
        ("5000.00", "CREDIT", "checking", 500000),
        # Credit card: amount is positive for purchases (docs: "Sign Convention
        # for Credit Card Transactions"), negative for payments/refunds.
        ("89.90", "DEBIT", "credit_card", -8990),
        ("-1234.56", "CREDIT", "credit_card", 123456),
        ("-19.99", "CREDIT", "credit_card", 1999),
    ],
)
def test_sign_convention_spending_is_negative(
    amount: str, type_: str, kind: AccountKind, expected: int
) -> None:
    cents, mismatch = signed_cents(Decimal(amount), None, type_, kind)
    assert cents == expected
    assert mismatch is False


@pytest.mark.parametrize(
    ("amount", "kind", "expected"),
    [
        ("-150.25", "checking", -15025),
        ("150.25", "checking", 15025),
        ("89.90", "credit_card", -8990),
        ("-1234.56", "credit_card", 123456),
        ("-10.00", "other", -1000),
    ],
)
def test_sign_fallback_without_type(amount: str, kind: AccountKind, expected: int) -> None:
    assert signed_cents(Decimal(amount), None, None, kind) == (expected, False)


def test_sign_mismatch_is_flagged_and_type_wins() -> None:
    # A card row whose amount sign contradicts its type: trust `type`, flag it.
    cents, mismatch = signed_cents(Decimal("-50.00"), None, "DEBIT", "credit_card")
    assert cents == -5000
    assert mismatch is True


def test_amount_in_account_currency_is_the_magnitude() -> None:
    cents, _ = signed_cents(Decimal("10.00"), Decimal("55.37"), "DEBIT", "credit_card")
    assert cents == -5537


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-10-05T14:22:10.123Z", date(2026, 10, 5)),
        # Late evening in São Paulo is the next day in UTC.
        ("2026-10-01T01:30:00.000Z", date(2026, 9, 30)),
        # 03:00Z is São Paulo midnight.
        ("2026-10-01T03:00:00.000Z", date(2026, 10, 1)),
        # Exactly UTC midnight is a calendar date: keep it.
        ("2026-10-01T00:00:00.000Z", date(2026, 10, 1)),
        ("2026-10-01", date(2026, 10, 1)),
    ],
)
def test_posted_date_sao_paulo(raw: str, expected: date) -> None:
    assert posted_date(raw) == expected


@pytest.mark.parametrize(
    ("doc", "expected"),
    [
        ("000.000.000-00", "00000000000"),
        ("00.000.000/0000-00", "00000000000000"),
        ("***.***.000-00", None),  # masked
        ("123", None),
        (None, None),
    ],
)
def test_document_digits(doc: str | None, expected: str | None) -> None:
    assert document_digits(doc) == expected


def test_account_kind_and_mask() -> None:
    assert account_kind("CHECKING_ACCOUNT", "BANK") == "checking"
    assert account_kind("CREDIT_CARD", "CREDIT") == "credit_card"
    assert account_kind("SAVINGS_ACCOUNT", "BANK") == "other"
    assert mask_number("0000/12345-6") == "****45-6"
    assert mask_number(None) is None


def test_normalize_investment_gross_net_and_contracted_rate() -> None:
    raw = _RawInvestment.model_validate(load("investments_page2.json")["results"][1])
    inv = normalize_investment(raw)
    assert inv.source == "pluggy" and inv.type == "FIXED_INCOME" and inv.subtype == "TREASURY"
    assert (inv.gross_cents, inv.net_cents, inv.invested_cents) == (400000, 390000, None)
    assert inv.rate == 6.25 and inv.rate_type == "IPCA"  # fixedAnnualRate when rate is null
    assert inv.due_date == date(2035, 5, 15) and inv.as_of == date(2026, 11, 14)
    assert inv.quantity == 1.5


def test_normalize_investment_rounds_and_keeps_missing_as_none() -> None:
    first = load("investments_page1.json")["results"]
    cdb = normalize_investment(_RawInvestment.model_validate(first[0]))
    assert cdb.gross_cents == 1052346 and cdb.invested_cents == 1000000 and cdb.rate == 110
    assert cdb.due_date == date(2028, 6, 15)
    assert cdb.grace_period_date == date(2026, 12, 15)
    assert (cdb.income_tax_cents, cdb.iof_cents, cdb.withdrawable_cents) == (10123, 0, 1000050)
    assert cdb.issuer == "BANCO SINTETICO S.A."
    fund = normalize_investment(_RawInvestment.model_validate(first[1]))
    assert fund.rate is None and fund.due_date is None and fund.invested_cents is None
    assert fund.grace_period_date is None and fund.income_tax_cents is None
    assert fund.withdrawable_cents is None and fund.issuer is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12", "2026-12"),
        ("2026-12-01T00:00:00.000Z", "2026-12"),
        ("0001-01", None),
        ("2026-13", None),
        ("", None),
        (None, None),
    ],
)
def test_bill_month(raw: str | None, expected: str | None) -> None:
    assert bill_month(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(5812, 5812), ("0742", 742), (" 5411 ", 5411), (0, None), (10000, None), ("x", None)],
)
def test_mcc_code(raw: int | str | None, expected: int | None) -> None:
    assert mcc_code(raw) == expected
