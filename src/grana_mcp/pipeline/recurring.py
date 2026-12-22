"""Recurring charges (subscriptions) detection. Pure functions + one read-only query.

A series is recurring when, for the same merchant key:

* there are at least ``MIN_OCCURRENCES`` charges whose amounts are within
  ``TOLERANCE`` (±10%) of the most recent charge;
* the gaps between consecutive charges in that series are "about a month"
  (``MIN_GAP``..``MAX_GAP`` days), at most one charge per gap;
* at least ``MIN_SHARE`` of the merchant's charges in that time span belong to
  the series (a supermarket visited weekly is not a subscription);
* card installments ("parcela x/y") are not subscriptions and are ignored.

A series is ``active`` when its last charge is at most ``ACTIVE_DAYS`` old.

The next dates follow the usual day of the month ("every 1st"). When no charge ever
fell on a weekend or holiday, they move to the next business day.

Income (salary, pró-labore, rent received) uses the same walk with a wider
amount tolerance (``INCOME_TOLERANCE``).
"""

from __future__ import annotations

import calendar
import re
import sqlite3
import statistics
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise

from grana_mcp.analytics import queries
from grana_mcp.analytics.periods import shift_month
from grana_mcp.business_days import is_business_day, next_business_day
from grana_mcp.pipeline.categorize import norm
from grana_mcp.privacy.redact import PERSON_LABEL, looks_like_person_transfer

MIN_OCCURRENCES = 3
TOLERANCE = 0.10
MIN_GAP = 20
MAX_GAP = 40
ACTIVE_DAYS = 45
# Share of the merchant's charges (in the series' time span) that belong to the series.
# Frequent merchants (supermarket, rides) form monthly chains by chance; a
# subscription is (almost) the only thing charged by that merchant.
MIN_SHARE = 0.6
INCOME_TOLERANCE = 0.20
DAY_SPREAD = 5  # days around the usual day of the month

_CODE_TOKEN_RE = re.compile(r"^[a-z]+\d[a-z0-9]*$")  # "p46fb", "raia2153", "lj27"


def merchant_key(clean_merchant: str | None) -> str:
    """Stable key for grouping: normalized merchant without reference codes."""
    tokens = [t for t in norm(clean_merchant).split() if not _CODE_TOKEN_RE.match(t)]
    return " ".join(tokens)


@dataclass(frozen=True, slots=True)
class Charge:
    key: str
    label: str
    category: str
    posted: date
    cents: int  # positive spending


@dataclass(frozen=True, slots=True)
class Series:
    key: str
    label: str
    category: str
    occurrences: int
    last_date: date
    last_cents: int
    median_cents: int
    previous_cents: int | None
    next_expected: date
    active: bool
    interval_days: int = 30
    day: int | None = None  # usual day of the month; None = dates by interval_days
    business_days: bool = False

    @property
    def price_changed(self) -> bool:
        return self.previous_cents is not None and self.previous_cents != self.last_cents


def usual_day(dates: Sequence[date]) -> int | None:
    """Usual day of the month of ``dates``, or None when they are too spread out."""
    ref = dates[-1].day
    offsets = [(d.day - ref + 15) % 30 - 15 for d in dates]
    middle = statistics.median_low(offsets)
    if any(abs(o - middle) > DAY_SPREAD for o in offsets):
        return None
    day = ref + middle
    if day < 1:
        return 31
    return day if day <= 31 else 1


def in_month(year: int, month: int, day: int, business_days: bool = False) -> date:
    """``day`` of the month (its last day when shorter)."""
    d = date(year, month, min(day, calendar.monthrange(year, month)[1]))
    return next_business_day(d) if business_days else d


def _dates_after(last: date, interval: int, day: int | None, business_days: bool) -> Iterator[date]:
    if day is None:
        while True:
            last += timedelta(days=max(interval, MIN_GAP))
            yield last
    months = [shift_month(last.year, last.month, k) for k in (-1, 0, 1)]
    y, m = min(months, key=lambda ym: abs((in_month(ym[0], ym[1], day) - last).days))
    while True:
        y, m = shift_month(y, m, 1)
        yield in_month(y, m, day, business_days)


def expected_dates(s: Series) -> Iterator[date]:
    """Endless dates of the next charges, from ``s.next_expected``."""
    yield s.next_expected
    yield from _dates_after(s.next_expected, s.interval_days, s.day, s.business_days)


def _within(cents: int, ref: int, tolerance: float = TOLERANCE) -> bool:
    return abs(cents - ref) <= ref * tolerance


def detect(charges: Iterable[Charge], today: date, tolerance: float = TOLERANCE) -> list[Series]:
    groups: dict[str, list[Charge]] = defaultdict(list)
    for c in charges:
        if c.key:
            groups[c.key].append(c)
    found: list[Series] = []
    for key, items in groups.items():
        series = _series_from(sorted(items, key=lambda c: (c.posted, c.cents)), tolerance)
        if len(series) < MIN_OCCURRENCES:
            continue
        span = [c for c in items if series[0].posted <= c.posted <= series[-1].posted]
        if len(series) < MIN_SHARE * len(span):
            continue
        last = series[-1]
        gaps = [(b.posted - a.posted).days for a, b in pairwise(series)]
        avg_gap = round(statistics.mean(gaps))
        day = usual_day([c.posted for c in series])
        business = all(is_business_day(c.posted) for c in series)
        found.append(
            Series(
                key=key,
                label=last.label,
                category=last.category,
                occurrences=len(series),
                last_date=last.posted,
                last_cents=last.cents,
                median_cents=int(statistics.median(c.cents for c in series)),
                previous_cents=series[-2].cents,
                next_expected=next(_dates_after(last.posted, avg_gap, day, business)),
                active=(today - last.posted).days <= ACTIVE_DAYS,
                interval_days=avg_gap,
                day=day,
                business_days=business,
            )
        )
    return sorted(found, key=lambda s: (not s.active, -s.last_cents, s.key))


def _series_from(items: Sequence[Charge], tolerance: float = TOLERANCE) -> list[Charge]:
    """Walk back from the most recent charge, keeping charges with a similar
    amount spaced about a month apart. Stops at the first gap that is too long."""
    if not items:
        return []
    ref = items[-1].cents
    chain = [items[-1]]
    for c in reversed(items[:-1]):
        if not _within(c.cents, ref, tolerance):
            continue
        gap = (chain[-1].posted - c.posted).days
        if gap < MIN_GAP:
            continue  # same-month duplicate/extra purchase: skip it
        if gap > MAX_GAP:
            break
        chain.append(c)
    return list(reversed(chain))


def load_charges(
    conn: sqlite3.Connection, today: date, where_extra: str = "", params: Sequence[object] = ()
) -> list[Charge]:
    """Spending rows of the last 400 days (no installments, no excluded, not future)."""
    start = today - timedelta(days=400)
    rows = conn.execute(
        "SELECT t.posted_date, t.amount_cents, t.description_clean, t.description_raw, "  # noqa: S608
        "COALESCE(t.category, 'Outros') AS category, t.counterpart_doc_type, "
        "t.counterpart_doc_hash, t.operation_type "
        f"FROM {queries.TX_FROM} "
        "WHERE t.amount_cents < 0 AND t.excluded_reason IS NULL "
        "AND t.installment_total IS NULL AND t.posted_date >= ? AND t.posted_date <= ?"
        + where_extra,
        [start.isoformat(), today.isoformat(), *params],
    ).fetchall()
    out = []
    for r in rows:
        if looks_like_person_transfer(
            r[3], counterpart_doc_hash=r[6], counterpart_doc_type=r[5], operation_type=r[7]
        ):
            continue  # transfers to natural persons: never listed by name
        label = r[2] or r[3] or ""
        out.append(
            Charge(
                key=merchant_key(label),
                label=label,
                category=r[4],
                posted=date.fromisoformat(r[0]),
                cents=-r[1],
            )
        )
    return out


TRANSFER_IN = "Transferência de "
TRANSFER_OUT = "Transferência para "


def transfer_key(person: str) -> str:
    """Series key of the transfers to/from a person of the household."""
    return f"transfer:{person}"


PERSON_IN_LABEL = "PIX de pessoa física"
SELF_KEY_SQL = "COALESCE(pe.id, t.profile_id)"
OTHER_KEY_SQL = "COALESCE(oa.owner_person_id, ot.profile_id, oh.person_id)"
OTHER_JOIN = (
    "LEFT JOIN transactions ot ON ot.id = t.excluded_pair_id "
    "LEFT JOIN accounts oa ON oa.id = ot.account_id "
    "LEFT JOIN household_docs oh ON oh.doc_hash = t.counterpart_doc_hash "
    "AND oh.person_id IS NOT NULL "
    f"LEFT JOIN people ope ON ope.id = {OTHER_KEY_SQL}"
)


def load_cash_flows(
    conn: sqlite3.Connection, today: date, *, income: bool, person: str | None = None
) -> list[Charge]:
    """Money in (``income``) or out of non-card accounts in the last 400 days.

    With ``person``, only that person's accounts, and transfers to/from another
    person of the household count (they are internal only for the household as a
    whole). Transfers to/from third-party persons are kept, under a masked label.
    """
    start = today - timedelta(days=400)
    sign = ">" if income else "<"
    sql = (
        "SELECT t.posted_date, t.amount_cents, t.description_clean, t.description_raw, "  # noqa: S608
        "COALESCE(t.category, 'Outros') AS category, t.counterpart_doc_type, "
        "t.counterpart_doc_hash, t.operation_type, t.excluded_reason, "
        f"{OTHER_KEY_SQL} AS other_key, COALESCE(ope.display_name, {OTHER_KEY_SQL}) AS other "
        f"FROM {queries.TX_FROM} {OTHER_JOIN} "
        f"WHERE t.amount_cents {sign} 0 AND a.kind != 'credit_card' "
        "AND t.installment_total IS NULL AND t.review_flag IS NULL "
        "AND t.posted_date >= ? AND t.posted_date <= ? "
    )
    params: list[object] = [start.isoformat(), today.isoformat()]
    if person is None:
        sql += "AND t.excluded_reason IS NULL"
    else:
        sql += (
            f"AND {SELF_KEY_SQL} = ? AND (t.excluded_reason IS NULL OR "
            f"(t.excluded_reason = 'internal_transfer' AND {OTHER_KEY_SQL} IS NOT NULL "
            f"AND {OTHER_KEY_SQL} != {SELF_KEY_SQL}))"
        )
        params.append(person)
    out = []
    for r in conn.execute(sql, params).fetchall():
        if r[8] == "internal_transfer":
            key = transfer_key(r[9])
            label = f"{TRANSFER_IN if income else TRANSFER_OUT}{r[10]}"
        elif looks_like_person_transfer(
            r[3], counterpart_doc_hash=r[6], counterpart_doc_type=r[5], operation_type=r[7]
        ):
            key = f"person:{r[6] or merchant_key(r[2] or r[3])}"
            label = PERSON_IN_LABEL if income else PERSON_LABEL
        else:
            label = r[2] or r[3] or ""
            key = merchant_key(label)
        out.append(
            Charge(
                key=key,
                label=label,
                category=r[4],
                posted=date.fromisoformat(r[0]),
                cents=abs(r[1]),
            )
        )
    return out
