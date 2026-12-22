"""Cash forecast and future commitments, per person (read-only, no network).

Forecast, from today to ``until`` (at most ``MAX_DAYS`` ahead)::

    balance of the person's non-card accounts
    + expected income (recurring credits)
    - recurring debits from those accounts (card ones are inside the bills)
    - card bills due in the window (closed: what is left to pay; open: the estimate)
    - variable spending left in the month's budgets (optional)
    - for a company (``analytics.company``): taxes and usual costs, which vary too much
      to be recurring

Per person, a transfer to/from another person of the household is a real in/out;
in the consolidated view it is internal and left out.

Commitments: what is already set for the next months, per person: card
installments (by the owner of the card used), loan installments and recurring
charges (estimate, no end date).
"""

from __future__ import annotations

import calendar
import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from grana_mcp import board
from grana_mcp.analytics import company, queries
from grana_mcp.analytics import loans as loan_data
from grana_mcp.analytics.card_bill import add_month, estimate_open_bill, last_closed_bill
from grana_mcp.analytics.periods import shift_month
from grana_mcp.money import format_brl
from grana_mcp.pipeline import recurring
from grana_mcp.privacy.redact import sanitize_text

MAX_DAYS = 45
DEFAULT_MONTHS = 6
MAX_MONTHS = 12
INCOME_GRACE_DAYS = 7
EXPENSE_GRACE_DAYS = 5
STALE_BALANCE_DAYS = 2
LOAN_MATCH = 0.10

INCOME = "receita"
RECURRING = "recorrente"
BILL = "fatura"
OPEN_BILL = "fatura aberta"
VARIABLE = "gastos variáveis"
TAX = "impostos"
COMPANY_COST = "outras contas"

INSTALLMENTS = "parcelas do cartão"
LOAN = "financiamento"

PERSON_KEY_SQL = "COALESCE(a.owner_person_id, i.profile_id)"
PERSON_NAME_SQL = f"COALESCE(pe.display_name, pr.display_name, {PERSON_KEY_SQL})"
ACCOUNT_PEOPLE_JOIN = (
    "LEFT JOIN items i ON i.id = a.item_id LEFT JOIN people pe ON pe.id = a.owner_person_id "
    "LEFT JOIN profiles pr ON pr.id = i.profile_id"
)


@dataclass(frozen=True, slots=True)
class Event:
    when: date
    cents: int  # money in > 0, money out < 0
    kind: str
    label: str
    category: str | None = None
    estimate: bool = False


@dataclass(frozen=True, slots=True)
class Budget:
    category: str
    limit_cents: int
    spent_cents: int


@dataclass(frozen=True, slots=True)
class Walk:
    end_cents: int
    lowest_date: date
    lowest_cents: int
    first_negative: date | None


@dataclass
class Forecast:
    person: str | None
    name: str
    today: date
    until: date
    start_cents: int
    n_accounts: int
    n_with_balance: int
    balance_as_of: str | None
    events: list[Event] = field(default_factory=list)
    with_income: Walk | None = None
    without_income: Walk | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class Commitment:
    kind: str
    label: str
    by_month: dict[str, int]  # "YYYY-MM" -> cents
    ends: str | None  # last month with a payment; None = no end date known
    estimate: bool = False


# --- pure parts ---


def end_of_month(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def ddmm(d: date) -> str:
    return d.strftime("%d/%m")


def upcoming(s: recurring.Series, today: date, until: date, grace: int) -> list[date]:
    """Dates of the next charges of ``s`` from ``today`` to ``until``. One that is late
    by at most ``grace`` days is still expected, today."""
    out: list[date] = []
    for d in recurring.expected_dates(s):
        if d > until:
            break
        if d >= today:
            out.append(d)
        elif d == s.next_expected and (today - d).days <= grace:
            out.append(today)
    return out


def is_late(s: recurring.Series, today: date, grace: int) -> bool:
    return s.active and (today - s.next_expected).days > grace


def walk(start_cents: int, events: Iterable[Event], today: date) -> Walk:
    balance = start_cents
    lowest = (today, start_cents)
    first_negative = today if start_cents < 0 else None
    by_day: dict[date, int] = defaultdict(int)
    for e in events:
        by_day[e.when] += e.cents
    for d in sorted(by_day):
        balance += by_day[d]
        if balance < lowest[1]:
            lowest = (d, balance)
        if balance < 0 and first_negative is None:
            first_negative = d
    return Walk(balance, lowest[0], lowest[1], first_negative)


def _matches(category: str | None, budget: str) -> bool:
    if not category:
        return False
    full = category.strip().lower()
    parent = full.split(queries.SUBCATEGORY_SEP)[0].strip()
    return budget.strip().lower() in (full, parent)


def variable_spending(
    budgets: Sequence[Budget], recurring_out: Sequence[Event], today: date, until: date
) -> list[Event]:
    """What is left of each monthly budget, spread over the remaining days, minus the
    recurring charges of the same category expected in that month."""
    per_day: dict[date, int] = defaultdict(int)
    start = today + timedelta(days=1)
    month_start = start.replace(day=1)
    while month_start <= until:
        month_end = end_of_month(month_start)
        days = [
            month_start + timedelta(days=i)
            for i in range((month_end - month_start).days + 1)
            if start <= month_start + timedelta(days=i) <= until
        ]
        in_month = month_start == today.replace(day=1)
        share = len(days) / month_end.day
        for b in budgets:
            left = b.limit_cents - b.spent_cents if in_month else round(b.limit_cents * share)
            left -= sum(
                -e.cents
                for e in recurring_out
                if month_start <= e.when <= month_end and _matches(e.category, b.category)
            )
            if left <= 0 or not days:
                continue
            each, rest = divmod(left, len(days))
            for i, d in enumerate(days):
                per_day[d] += each + (rest if i == len(days) - 1 else 0)
        month_start = month_end + timedelta(days=1)
    return [
        Event(d, -c, VARIABLE, "Gastos variáveis (orçamento)", estimate=True)
        for d, c in sorted(per_day.items())
        if c
    ]


def month_keys(today: date, months: int) -> list[str]:
    return [
        f"{y:04d}-{m:02d}"
        for y, m in (shift_month(today.year, today.month, k) for k in range(1, months + 1))
    ]


def endings(items: Iterable[Commitment], months: Sequence[str]) -> list[tuple[str, str, int]]:
    """(from month, label, cents) of commitments whose last payment falls inside the
    horizon, before its last month: from the month after it, that much less per month."""
    out = []
    for c in items:
        if c.ends is None or c.ends not in months[:-1]:
            continue
        y, m = (int(x) for x in c.ends.split("-"))
        ny, nm = shift_month(y, m, 1)
        out.append((f"{ny:04d}-{nm:02d}", c.label, c.by_month.get(c.ends, 0)))
    return sorted(out, key=lambda x: (x[0], -x[2]))


# --- data ---


def people(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """(key, name) of every person owning a non-card account."""
    rows = conn.execute(
        f"SELECT DISTINCT {PERSON_KEY_SQL} AS k, {PERSON_NAME_SQL} AS n FROM accounts a "  # noqa: S608
        f"{ACCOUNT_PEOPLE_JOIN} WHERE a.kind != 'credit_card' ORDER BY n, k"
    ).fetchall()
    return [(str(r[0]), sanitize_text(r[1], 40) or str(r[0])) for r in rows]


def find_person(conn: sqlite3.Connection, ref: str) -> tuple[str, str] | None:
    needle = ref.strip().lower()
    known = {k: n for k, n in people(conn)}
    for r in conn.execute("SELECT id, display_name FROM people"):
        known.setdefault(r[0], sanitize_text(r[1], 40) or r[0])
    for k, n in known.items():
        if needle in (k.lower(), n.lower()):
            return k, n
    return None


def _person_sql(person: str | None) -> tuple[str, list[object]]:
    return ("", []) if person is None else (f" AND {PERSON_KEY_SQL} = ?", [person])


def _budgets(conn: sqlite3.Connection, today: date, person: str | None) -> tuple[list[Budget], int]:
    """Budgets of the person (all of them when consolidated) and how many were left
    out because they belong to the whole household."""
    chosen, household = [], 0
    for b in board.budgets(conn, today):
        if person is None or b.person_id == person:
            chosen.append(Budget(b.category, b.limit_cents, b.spent_cents))
        elif b.person_id is None:
            household += 1
    return chosen, household


def _bill_events(
    conn: sqlite3.Connection, today: date, until: date, person: str | None
) -> list[Event]:
    extra, params = _person_sql(person)
    cards = conn.execute(
        f"SELECT a.id, a.name, a.number_masked FROM accounts a {ACCOUNT_PEOPLE_JOIN} "  # noqa: S608
        f"WHERE a.kind = 'credit_card'{extra} ORDER BY a.name, a.id",
        params,
    ).fetchall()
    out = []
    for a in cards:
        label = queries.account_label(a["name"], a["number_masked"])
        bills = queries.closed_bills(conn, a["id"])
        for b in bills:
            if not today <= b.due_date <= until:
                continue
            paid, _ = queries.bill_payments_total(conn, b.id)
            left = b.total_cents - min(paid, b.total_cents)
            if left > 0:
                out.append(Event(b.due_date, -left, BILL, f"Fatura {label}"))
        previous = last_closed_bill(bills, today)
        if previous is None:
            continue
        due = add_month(previous.due_date)
        est = estimate_open_bill(queries.card_transactions(conn, a["id"]), bills, today)
        if today <= due <= until and est.estimated_cents and est.estimated_cents > 0:
            out.append(
                Event(due, -est.estimated_cents, OPEN_BILL, f"Fatura aberta {label}", estimate=True)
            )
    return out


def _balances(
    conn: sqlite3.Connection, today: date, person: str | None
) -> tuple[int, int, int, str | None, list[str]]:
    extra, params = _person_sql(person)
    rows = conn.execute(
        f"SELECT a.name, a.number_masked, a.balance_cents, a.balance_as_of "  # noqa: S608
        f"FROM accounts a {ACCOUNT_PEOPLE_JOIN} WHERE a.kind != 'credit_card'{extra}",
        params,
    ).fetchall()
    total, warnings, dates = 0, [], []
    missing = [r for r in rows if r["balance_cents"] is None]
    for r in rows:
        if r["balance_cents"] is None:
            continue
        total += r["balance_cents"]
        as_of = r["balance_as_of"]
        if as_of:
            dates.append(as_of[:10])
            when = date.fromisoformat(as_of[:10])
            if (today - when).days >= STALE_BALANCE_DAYS:
                warnings.append(
                    f"Saldo de {queries.account_label(r['name'], r['number_masked'])} é de "
                    f"{ddmm(when)}: a projeção parte de um saldo antigo."
                )
    if missing:
        warnings.append(
            f"{len(missing)} conta(s) sem saldo (importadas por OFX/CSV ou sem sync): "
            "ficaram fora do saldo inicial."
        )
    return total, len(rows), len(rows) - len(missing), min(dates, default=None), warnings


def _company_events(
    conn: sqlite3.Connection, fc: Forecast, firm: company.Company, with_costs: bool
) -> None:
    flows = company.load(conn, fc.today, firm)
    expected: dict[str, int] = defaultdict(int)
    known: dict[str, int] = defaultdict(int)
    for e in fc.events:
        if e.kind == INCOME:
            expected[e.when.strftime("%Y-%m")] += e.cents
        elif e.kind == RECURRING and not e.label.startswith(recurring.TRANSFER_OUT):
            known[e.when.strftime("%Y-%m")] -= e.cents
    for due in company.taxes(flows, fc.today, fc.until, expected):
        label = sanitize_text(due.label, 60) or "Impostos"
        fc.events.append(Event(due.when, -due.cents, TAX, label, estimate=True))
    if with_costs:
        for due in company.usual_costs(flows, fc.today, fc.until, known):
            fc.events.append(Event(due.when, -due.cents, COMPANY_COST, due.label, estimate=True))


def cash_forecast(
    conn: sqlite3.Connection,
    today: date,
    until: date,
    person: str | None,
    name: str,
    *,
    company_costs: bool = True,
    skip_withdrawals: bool = False,
) -> Forecast:
    """``company_costs``: include the estimated taxes and usual costs when ``person`` is a
    company. ``skip_withdrawals``: leave out its recurring transfers to the partner."""
    start, n_accounts, n_with_balance, as_of, warnings = _balances(conn, today, person)
    fc = Forecast(
        person, name, today, until, start, n_accounts, n_with_balance, as_of, warnings=warnings
    )

    firm = company.find(conn, person) if person else None
    estimated = firm is not None and company_costs

    income = recurring.detect(
        recurring.load_cash_flows(conn, today, income=True, person=person),
        today,
        recurring.INCOME_TOLERANCE,
    )
    for s in income:
        if not s.active:
            continue
        label = sanitize_text(s.label, 60) or s.key
        for d in upcoming(s, today, until, INCOME_GRACE_DAYS):
            fc.events.append(Event(d, s.median_cents, INCOME, label, s.category, estimate=True))
        if is_late(s, today, INCOME_GRACE_DAYS):
            fc.warnings.append(
                f"Receita esperada não entrou: {label}, ~{format_brl(s.median_cents)} "
                f"previsto para {ddmm(s.next_expected)}."
            )

    spending = recurring.detect(
        recurring.load_cash_flows(conn, today, income=False, person=person), today
    )
    for s in spending:
        if not s.active or (estimated and company.is_tax(s.category)):
            continue
        if skip_withdrawals and firm and s.key == recurring.transfer_key(firm.partner):
            continue
        label = sanitize_text(s.label, 60) or s.key
        for d in upcoming(s, today, until, EXPENSE_GRACE_DAYS):
            fc.events.append(Event(d, -s.last_cents, RECURRING, label, s.category))

    fc.events.extend(_bill_events(conn, today, until, person))

    budgets, household = _budgets(conn, today, person)
    if firm is not None and company_costs:
        _company_events(conn, fc, firm, with_costs=not budgets)
    recurring_out = [e for e in fc.events if e.kind == RECURRING]
    fc.events.extend(variable_spending(budgets, recurring_out, today, until))
    if budgets:
        fc.warnings.append(
            "Gastos variáveis estimados pelo que falta de cada orçamento do mês; parte "
            "deles pode ser no cartão e só sair na fatura seguinte."
        )
    else:
        fc.warnings.append(
            "Sem orçamento cadastrado: a projeção não estima gastos variáveis (mercado, "
            "restaurantes etc.), só recorrentes e faturas. Use set_budget para incluí-los."
        )
    if household:
        fc.warnings.append(
            f"{household} orçamento(s) da casa toda (sem pessoa) só entram na projeção consolidada."
        )

    fc.events.sort(key=lambda e: (e.when, e.cents))
    fc.with_income = walk(start, fc.events, today)
    fc.without_income = walk(start, (e for e in fc.events if e.kind != INCOME), today)
    return fc


# --- commitments ---


def card_installments(
    conn: sqlite3.Connection,
    today: date,
    person: str | None,
    splits: Mapping[str, list[tuple[str, int]]] | None = None,
) -> list[tuple[str | None, Commitment]]:
    """Installments to come per card user; ``splits`` (tx id -> (person, cents)) overrides
    the card user of a purchase."""
    splits = splits or {}
    out: list[tuple[str | None, Commitment]] = []
    for a in queries.card_accounts(conn):
        owner_of = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT t.id, COALESCE(co.person_id, a.owner_person_id, i.profile_id) "
                "FROM transactions t JOIN accounts a ON a.id = t.account_id "
                "LEFT JOIN items i ON i.id = a.item_id "
                "LEFT JOIN card_owners co ON co.account_id = t.account_id "
                "AND co.card_number = t.card_number WHERE t.account_id = ?",
                (a["id"],),
            )
        }
        txs = queries.card_transactions(conn, a["id"])
        est = estimate_open_bill(txs, queries.closed_bills(conn, a["id"]), today)
        cutoff = (
            est.next_closing_date - timedelta(days=1)
            if est.by_bank and est.next_closing_date
            else today
        )
        due: list[tuple[str, date, int]] = [
            (t.id, t.posted_date, -t.amount_cents)
            for t in txs
            if t.posted_date > cutoff and t.amount_cents < 0 and not t.bill_id
        ]
        if est.next_closing_date:
            for e in est.expected_installments:
                month = est.next_closing_date
                for _ in range(e.number + 1, e.total + 1):
                    month = add_month(month)
                    due.append((e.source_id, month, -e.amount_cents))
        buckets: dict[str | None, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for tx_id, when, cents in due:
            parts: list[tuple[str | None, int]] = list(splits.get(tx_id, []))
            for who, part in parts or [(owner_of.get(tx_id), cents)]:
                buckets[who][when.strftime("%Y-%m")] += part
        label = f"Parcelas no {queries.account_label(a['name'], a['number_masked'])}"
        for who, by_month in buckets.items():
            if person is not None and who != person:
                continue
            out.append((who, Commitment(INSTALLMENTS, label, dict(by_month), max(by_month))))
    return out


def item_owner(conn: sqlite3.Connection) -> dict[str, str]:
    """Item -> person, when all its non-card accounts belong to the same person."""
    owners: dict[str, set[str]] = defaultdict(set)
    for r in conn.execute(
        f"SELECT a.item_id, {PERSON_KEY_SQL} FROM accounts a {ACCOUNT_PEOPLE_JOIN} "  # noqa: S608
        "WHERE a.kind != 'credit_card'"
    ):
        owners[r[0]].add(r[1])
    return {item: next(iter(keys)) for item, keys in owners.items() if len(keys) == 1}


def _loans(
    conn: sqlite3.Connection, today: date, months: Sequence[str], person: str | None
) -> list[tuple[str | None, Commitment]]:
    owner_by_item = item_owner(conn)
    loan_item = {
        r[0]: (r[1], r[2]) for r in conn.execute("SELECT id, item_id, profile_id FROM loans")
    }
    out: list[tuple[str | None, Commitment]] = []
    this_month = today.strftime("%Y-%m")
    for c in loan_data.contracts(conn, today):
        inst = c.get("installments")
        monthly = c.get("recent_installment")
        if not inst or not monthly or not inst["remaining"]:
            continue
        if inst["unit"] != loan_data.UNIT_LABELS["MONTH"]:
            continue
        item, profile = loan_item[c["id"]]
        who = owner_by_item.get(item, profile)
        if person is not None and who != person:
            continue
        paid_this_month = (c.get("last_payment") or {}).get("date", "")[:7] == this_month
        first = 1 if paid_this_month else 0
        y, m = shift_month(today.year, today.month, first + int(inst["remaining"]) - 1)
        ends = f"{y:04d}-{m:02d}"
        by_month = {k: int(monthly["cents"]) for k in months if k <= ends}
        label = " · ".join(x for x in (c["type"] or c["kind"], c["institution"]) if x)
        out.append((who, Commitment(LOAN, label, by_month, ends, estimate=True)))
    return out


def _recurring(
    conn: sqlite3.Connection,
    today: date,
    months: Sequence[str],
    person: str | None,
    loan_cents: Sequence[int],
    all_people: bool = False,
) -> list[Commitment]:
    if person is None and not all_people:
        return []
    series = recurring.detect(
        recurring.load_cash_flows(conn, today, income=False, person=person), today
    )
    extra = " AND a.kind = 'credit_card'"
    params: list[object] = []
    if person is not None:
        extra += f" AND {recurring.SELF_KEY_SQL} = ?"
        params.append(person)
    series += recurring.detect(recurring.load_charges(conn, today, extra, params), today)
    out = []
    for s in series:
        if not s.active:
            continue
        if any(abs(s.median_cents - c) <= c * LOAN_MATCH for c in loan_cents):
            continue  # the loan installment debited in the account
        label = sanitize_text(s.label, 60) or s.key
        out.append(Commitment(RECURRING, label, dict.fromkeys(months, s.median_cents), None, True))
    return out


def commitments(
    conn: sqlite3.Connection,
    today: date,
    months: int,
    person: str | None = None,
    consolidated: bool = False,
) -> dict[str | None, list[Commitment]]:
    """Commitments of the next ``months`` months per person, or under the ``None`` key
    when ``consolidated`` (transfers between people of the household left out)."""
    keys = month_keys(today, months)
    scope = None if consolidated else person
    raw = card_installments(conn, today, scope) + _loans(conn, today, keys, scope)
    grouped: dict[str | None, list[Commitment]] = defaultdict(list)
    for who, c in raw:
        c.by_month = {k: v for k, v in c.by_month.items() if k in keys}
        if c.by_month:
            grouped[None if consolidated else who].append(c)
    owners: set[str | None]
    if consolidated:
        owners = {None}
    elif person is not None:
        owners = {person}
    else:
        owners = set(grouped) | {k for k, _ in people(conn)}
    for who in owners:
        loan_cents = [
            next(iter(c.by_month.values())) for c in grouped.get(who, []) if c.kind == LOAN
        ]
        grouped[who].extend(_recurring(conn, today, keys, who, loan_cents, all_people=consolidated))
    return {k: v for k, v in grouped.items() if v}
