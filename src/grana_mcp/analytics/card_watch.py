"""Additional cards above the expected spending, while the bill is still open.

What is expected of a person is the amount the holder set (``people.expected_card_cents``)
or, without one, the median of their previous closed bills. It covers all the
person's cards together. The open bill includes its installments, as in ``card_bill``;
in the days after a closing, the bill that just closed is checked instead, so that a
weekly reader does not miss it.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from grana_mcp.analytics import queries, settlement
from grana_mcp.analytics.card_bill import estimate_open_bill

USUAL_BILLS = 6
MIN_USUAL_BILLS = 3
USUAL_RATIO = 1.5
USUAL_MIN_EXCESS = 150_00
JUST_CLOSED_DAYS = 7


@dataclass
class CardUse:
    person: str
    name: str
    expected_cents: int | None = None
    usual_cents: int | None = 0  # None: some card has too few closed bills to compare
    open_cents: int = 0
    open_closing: date | None = None  # earliest next closing, when known
    checked_cents: int = 0  # the bill that just closed, or the open one
    just_closed: date | None = None

    @property
    def over(self) -> bool:
        if self.expected_cents is not None:
            return self.checked_cents > self.expected_cents
        if self.usual_cents is None:
            return False
        return (
            self.checked_cents - self.usual_cents >= USUAL_MIN_EXCESS
            and self.checked_cents >= self.usual_cents * USUAL_RATIO
        )


def usual(previous: list[int]) -> int | None:
    """Median of the last bills (oldest first), or None with too little history."""
    if len(previous) < MIN_USUAL_BILLS:
        return None
    return round(median(previous[-USUAL_BILLS:]))


def _open_shares(
    conn: sqlite3.Connection, cards: settlement.Cards, account_id: str, today: date
) -> tuple[dict[str, int], date | None]:
    """Net cents per person on the open bill of an account, and its estimated closing."""
    txs = {t.id: t for t in queries.card_transactions(conn, account_id)}
    est = estimate_open_bill(txs.values(), queries.closed_bills(conn, account_id), today)
    out: dict[str, int] = defaultdict(int)
    for tx_id in [*est.item_ids, *(e.source_id for e in est.expected_installments)]:
        t = txs[tx_id]
        if t.is_payment or t.excluded_reason not in settlement.COUNTED_EXCLUSIONS:
            continue
        for person, cents in cards.shares(tx_id):
            out[person] += cents if t.amount_cents < 0 else -cents
    return out, est.next_closing_date


def compute(conn: sqlite3.Connection, today: date) -> dict[str, CardUse]:
    """Current card spending of each person who uses a card of someone else."""
    cards = settlement.Cards(conn)
    expected = {
        r[0]: r[1]
        for r in conn.execute(
            "SELECT id, expected_card_cents FROM people WHERE expected_card_cents > 0"
        )
    }
    closed = {
        (s.person, b.bill_id): b.owed_cents
        for s in settlement.compute(conn, today)[0]
        for b in s.bills
    }
    out: dict[str, CardUse] = {}
    for account_id in [a["id"] for a in queries.card_accounts(conn)]:
        holder = cards.holders.get(account_id)
        if holder is None:
            continue
        bills = sorted(
            (b.closing_date or b.due_date, b.id)
            for b in queries.closed_bills(conn, account_id)
            if (b.closing_date or b.due_date) <= today
        )
        ids = {bill_id for _, bill_id in bills}
        open_now, closing = _open_shares(conn, cards, account_id, today)
        for person in sorted(set(open_now) | {p for p, b in closed if b in ids}):
            if person == holder:
                continue
            use = out.setdefault(person, CardUse(person, cards.names[person], expected.get(person)))
            first = next((i for i, (_, b) in enumerate(bills) if (person, b) in closed), len(bills))
            mine = [(when, closed.get((person, b), 0)) for when, b in bills[first:]]
            now = open_now.get(person, 0)
            use.open_cents += now
            if closing and now:
                use.open_closing = min(use.open_closing or closing, closing)
            if mine and mine[-1][0] > today - timedelta(days=JUST_CLOSED_DAYS):
                use.just_closed, now = mine.pop()
            use.checked_cents += now
            before = usual([cents for _, cents in mine])
            if before is not None and use.usual_cents is not None:
                use.usual_cents += before
            elif now:
                use.usual_cents = None
    return out
