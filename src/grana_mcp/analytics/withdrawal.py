"""How much can be taken out of a company now without missing its taxes and bills."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from grana_mcp.analytics import company, forecast
from grana_mcp.analytics.company import Company, month_of, shift

PRO_LABORE_SHARE = 0.28  # LC 123/2006, art. 18, § 5º-J and § 5º-M ("fator r")


@dataclass
class Withdrawal:
    firm: Company
    today: date
    until: date
    balance_cents: int
    has_balance: bool
    now_cents: int
    later_cents: int  # on top of ``now_cents``, if the expected income comes
    later_from: date | None
    income: list[forecast.Event]
    outflows: list[forecast.Event]
    taken_cents: int  # withdrawn in the month so far
    income_month: str
    income_month_cents: int
    warnings: list[str]

    @property
    def pro_labore_reference_cents(self) -> int:
        return round(self.income_month_cents * PRO_LABORE_SHARE)


def compute(conn: sqlite3.Connection, today: date, firm: Company) -> Withdrawal:
    """Up to next month's taxes. Income expected for this month is not counted in "now";
    next month's only covers that month's bills."""
    this_month = month_of(today)
    next_month_end = forecast.end_of_month(forecast.end_of_month(today) + timedelta(days=1))
    fc = forecast.cash_forecast(
        conn, today, next_month_end, firm.id, firm.name, skip_withdrawals=True
    )
    tax_dates = [
        e.when for e in fc.events if e.kind == forecast.TAX and month_of(e.when) > this_month
    ]
    until = max(tax_dates, default=next_month_end)
    events = [e for e in fc.events if e.when <= until]
    income = [e for e in events if e.kind == forecast.INCOME]
    due_now = sum(e.cents for e in events if e.cents < 0 and month_of(e.when) == this_month)
    next_month = sum(e.cents for e in events if month_of(e.when) > this_month)
    now = max(0, fc.start_cents + due_now + min(0, next_month) - firm.reserve_cents)
    end = fc.start_cents + sum(e.cents for e in events)
    flows = company.load(conn, today, firm)
    base = shift(this_month, -1)
    return Withdrawal(
        firm=firm,
        today=today,
        until=until,
        balance_cents=fc.start_cents,
        has_balance=fc.n_with_balance > 0,
        now_cents=now,
        later_cents=max(0, end - firm.reserve_cents - now) if income else 0,
        later_from=min((e.when for e in income), default=None),
        income=income,
        outflows=[e for e in events if e.cents < 0],
        taken_cents=company.by_month(flows.withdrawals).get(this_month, 0),
        income_month=base,
        income_month_cents=company.by_month(flows.income).get(base, 0),
        warnings=[w for w in fc.warnings if "orçamento" not in w.lower()],
    )
