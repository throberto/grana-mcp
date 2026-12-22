"""Cash of a company (PJ) owned by someone of the household: who withdraws from it, the
taxes to expect and its usual costs. No tax is calculated: the estimate is the share of
the previous month's income that was actually paid before.
"""

from __future__ import annotations

import sqlite3
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from grana_mcp.analytics import queries
from grana_mcp.analytics.periods import shift_month
from grana_mcp.money import format_brl
from grana_mcp.pipeline import recurring
from grana_mcp.pipeline.recurring import Charge
from grana_mcp.privacy.redact import sanitize_text

TAX_CATEGORY = "impostos e taxas"
HISTORY_MONTHS = 6
MIN_MONTHS = 3
SAME_AMOUNT = 0.10  # a payee whose months stay within ±10% has a fixed amount
SMALL_GAP = 0.20  # usual costs still to come below this share of the month are noise
COSTS_LABEL = "Outras contas da empresa (mediana)"


class CompanyError(ValueError):
    """Message in pt-BR, safe to show."""


@dataclass(frozen=True, slots=True)
class Company:
    id: str
    name: str
    partner: str
    partner_name: str
    reserve_cents: int


@dataclass(frozen=True, slots=True)
class Flows:
    income: list[Charge]  # from outside the household
    taxes: list[Charge]
    costs: list[Charge]  # neither taxes nor transfers to the household
    withdrawals: list[Charge]


@dataclass(frozen=True, slots=True)
class Due:
    when: date
    cents: int
    label: str


def month_of(d: date) -> str:
    return d.strftime("%Y-%m")


def shift(month: str, n: int) -> str:
    y, m = shift_month(int(month[:4]), int(month[5:]), n)
    return f"{y:04d}-{m:02d}"


def is_tax(category: str | None) -> bool:
    return (category or "").split(queries.SUBCATEGORY_SEP)[0].strip().lower() == TAX_CATEGORY


# --- settings ---


def companies(conn: sqlite3.Connection) -> list[Company]:
    return [
        Company(
            r["id"],
            sanitize_text(r["display_name"], 40) or r["id"],
            r["withdraws_to"],
            sanitize_text(r["partner_name"], 40) or r["withdraws_to"],
            r["reserve_cents"],
        )
        for r in conn.execute(
            "SELECT c.id, c.display_name, c.withdraws_to, c.reserve_cents, "
            "p.display_name AS partner_name FROM people c JOIN people p ON p.id = c.withdraws_to "
            "ORDER BY c.display_name, c.id"
        )
    ]


def find(conn: sqlite3.Connection, person: str) -> Company | None:
    return next((c for c in companies(conn) if c.id == person), None)


def _person(conn: sqlite3.Connection, ref: str) -> sqlite3.Row:
    needle = ref.strip()
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM people WHERE id = ? OR lower(display_name) = lower(?) "
        "ORDER BY id = ? DESC LIMIT 1",
        (needle, needle, needle),
    ).fetchone()
    if row is None:
        raise CompanyError(f"Pessoa '{sanitize_text(ref, 32)}' não encontrada.")
    return row


def set_partner(
    conn: sqlite3.Connection, company: str, partner: str, reserve: float | None = None
) -> str:
    """Link ``company`` to who withdraws from it; ``partner`` '-' removes the link. A
    ``reserve`` of None keeps the current one."""
    firm = _person(conn, company)
    name = sanitize_text(firm["display_name"], 40)
    if partner.strip() == "-":
        conn.execute(
            "UPDATE people SET withdraws_to = NULL, reserve_cents = 0 WHERE id = ?", (firm["id"],)
        )
        conn.commit()
        return f"{name} deixou de ser tratada como empresa."
    who = _person(conn, partner)
    if who["id"] == firm["id"]:
        raise CompanyError("A empresa e quem recebe a retirada precisam ser pessoas diferentes.")
    if who["withdraws_to"] is not None:
        raise CompanyError("Quem recebe a retirada não pode ser outra empresa.")
    if reserve is not None and not 0 <= reserve < 1e9:
        raise CompanyError("A reserva deve ser um valor em reais, zero ou mais.")
    cents = firm["reserve_cents"] if reserve is None else round(reserve * 100)
    conn.execute(
        "UPDATE people SET withdraws_to = ?, reserve_cents = ? WHERE id = ?",
        (who["id"], cents, firm["id"]),
    )
    conn.commit()
    text = f"{name} é a empresa de {sanitize_text(who['display_name'], 40)}"
    return f"{text}, com reserva de {format_brl(cents)}." if cents else f"{text}, sem reserva."


# --- data ---


def load(conn: sqlite3.Connection, today: date, firm: Company) -> Flows:
    out = recurring.load_cash_flows(conn, today, income=False, person=firm.id)
    household = recurring.transfer_key("")
    outside = [c for c in out if not c.key.startswith(household)]
    return Flows(
        income=[
            c
            for c in recurring.load_cash_flows(conn, today, income=True, person=firm.id)
            if not c.key.startswith(household)
        ],
        taxes=[c for c in outside if is_tax(c.category)],
        costs=[c for c in outside if not is_tax(c.category)],
        withdrawals=[c for c in out if c.key == recurring.transfer_key(firm.partner)],
    )


def by_month(items: Iterable[Charge]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for c in items:
        out[month_of(c.posted)] += c.cents
    return out


# --- estimates (pure) ---


def _months(today: date, until: date) -> list[str]:
    out = [month_of(today)]
    while out[-1] < month_of(until):
        out.append(shift(out[-1], 1))
    return out


def _due_date(items: list[Charge], month: str, today: date) -> date:
    """Usual day in ``month``, from the last payment of each past month."""
    last: dict[str, date] = {}
    for c in items:
        m = month_of(c.posted)
        last[m] = max(last.get(m, c.posted), c.posted)
    day = statistics.median_low(sorted(d.day for d in last.values()))
    return max(today, recurring.in_month(int(month[:4]), int(month[5:]), day))


def _tax_amount(paid: Mapping[str, int], income: Mapping[str, int], base_cents: int) -> int:
    """The highest share of the income seen, so that the money
    set aside is enough."""
    amounts = [paid[m] for m in sorted(paid)]
    middle = statistics.median(amounts)
    if all(abs(a - middle) <= middle * SAME_AMOUNT for a in amounts):
        return amounts[-1]
    shares = [cents / income[shift(m, -1)] for m, cents in paid.items() if income.get(shift(m, -1))]
    return round(max(shares) * base_cents) if shares else max(amounts)


def taxes(flows: Flows, today: date, until: date, expected_income: Mapping[str, int]) -> list[Due]:
    """Taxes to pay from ``today`` to ``until``, per payee. ``expected_income``: income
    still to come, by month."""
    this_month = month_of(today)
    first = shift(this_month, -HISTORY_MONTHS)
    income = by_month(flows.income)
    payees: dict[str, list[Charge]] = defaultdict(list)
    for c in flows.taxes:
        if first <= month_of(c.posted) <= this_month:
            payees[c.key].append(c)
    out = []
    for items in payees.values():
        paid = by_month(items)
        if len(paid) < MIN_MONTHS or max(paid) < shift(this_month, -2):
            continue
        items.sort(key=lambda c: c.posted)
        past = {m: v for m, v in paid.items() if m != this_month}
        usual_count = statistics.median_low(
            sorted(sum(1 for c in items if month_of(c.posted) == m) for m in past)
        )
        for month in _months(today, until):
            base_month = shift(month, -1)
            base = income.get(base_month, 0) + expected_income.get(base_month, 0)
            history = past if month == this_month else paid
            cents = _tax_amount(history, income, base)
            if month == this_month:
                n = sum(1 for c in items if month_of(c.posted) == month)
                if n >= usual_count:
                    continue
                cents -= paid.get(month, 0)
            when = _due_date(items, month, today)
            if cents > 0 and when <= until:
                out.append(Due(when, cents, items[-1].label))
    return sorted(out, key=lambda d: (d.when, -d.cents))


def usual_costs(flows: Flows, today: date, until: date, known: Mapping[str, int]) -> list[Due]:
    """Median monthly costs, minus what was already paid and what is ``known`` to come
    (recurring charges), by month."""
    this_month = month_of(today)
    months = [shift(this_month, -k) for k in range(1, HISTORY_MONTHS + 1)]
    by_m = by_month(flows.costs)
    started = min((month_of(c.posted) for c in flows.income + flows.costs), default=this_month)
    months = [m for m in months if m >= started]
    if len(months) < MIN_MONTHS:
        return []
    usual = round(statistics.median(by_m.get(m, 0) for m in months))
    history = [c for c in flows.costs if month_of(c.posted) in months]
    out = []
    for month in _months(today, until):
        paid = by_m.get(month, 0) if month == this_month else 0
        left = usual - paid - known.get(month, 0)
        if not history or left <= usual * SMALL_GAP:
            continue
        when = _due_date(history, month, today)
        if when <= until:
            out.append(Due(when, left, COSTS_LABEL))
    return out
