"""SQL aggregations used by the MCP tools. Read-only; money stays ``int`` cents.

Spending = rows with ``amount_cents < 0`` and ``excluded_reason IS NULL``, dated
inside the period and not after ``today`` (future-dated rows are scheduled card
installments, reported only by ``card_bills``). Amounts returned here are
positive cents of spending.

Person of a row = owner of the card used (``card_owners``, for additional cards),
else owner of its account (``accounts.owner_person_id``); when neither is set, the
row's profile stands for the person (one person per profile, the pre-v3 behavior).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from grana_mcp.analytics.card_bill import CardTx, ClosedBill
from grana_mcp.analytics.periods import Period
from grana_mcp.privacy.redact import PERSON_LABEL, looks_like_person_transfer, sanitize_text

GroupBy = Literal["category", "subcategory", "merchant", "profile", "account", "person"]
FALLBACK_CATEGORY = "Outros"
UNKNOWN_MERCHANT = "(sem descrição)"


def category_sql(alias: str = "t") -> str:
    """The single place that decides a transaction's category.

    Phase 2: the local pipeline category (always NULL until Phase 4), else the
    Pluggy category (English), else "Outros". Phase 4 replaces this.
    """
    return (
        f"COALESCE(NULLIF({alias}.category, ''), NULLIF({alias}.provider_category, ''), "
        f"'{FALLBACK_CATEGORY}')"
    )


SUBCATEGORY_SEP = ">"


def parent_category_sql(alias: str = "t") -> str:
    """Top level of a category: "Financiamento > Veículo" -> "Financiamento".

    Subcategories are a naming convention ("Parent > Child"); a name without ">"
    is its own parent.
    """
    cat = category_sql(alias)
    return (
        f"CASE WHEN instr({cat}, '{SUBCATEGORY_SEP}') > 0 "
        f"THEN trim(substr({cat}, 1, instr({cat}, '{SUBCATEGORY_SEP}') - 1)) ELSE {cat} END"
    )


def category_match_sql(n: int, alias: str = "t") -> str:
    """Matches ``n`` lowercased names against the full category or its parent, so a
    filter on "Financiamento" also takes "Financiamento > Veículo"."""
    marks = ", ".join("?" * n)
    return (
        f"(lower({category_sql(alias)}) IN ({marks}) "
        f"OR lower({parent_category_sql(alias)}) IN ({marks}))"
    )


# --- merchant name fallback (until the Phase 3 normalizer exists) ---

_INSTALLMENT_RE = re.compile(
    r"(\s*-\s*parcela\s*\d+\s*/\s*\d+|\s+parc(ela)?\.?\s*\d+\s*/\s*\d+|\s+\d{1,2}\s*/\s*\d{1,2})\s*$",
    re.IGNORECASE,
)
_PREFIX_RE = re.compile(r"^(pg|mp|pag|ec|ifd|pagseguro|sumup|stone)\s*\*\s*", re.IGNORECASE)
_TRAILING_NUM_RE = re.compile(r"[\s\-*#]+\d{3,}\s*$")


def clean_description(text: str | None) -> str:
    """Best-effort merchant from a description: drop installment suffixes, acquirer
    prefixes and trailing reference numbers; normalize case and spaces."""
    value = sanitize_text(text) or ""
    value = _INSTALLMENT_RE.sub("", value)
    value = _PREFIX_RE.sub("", value)
    value = _TRAILING_NUM_RE.sub("", value)
    value = " ".join(value.split())
    return value.upper() if value else UNKNOWN_MERCHANT


def household_hashes(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT doc_hash FROM household_docs")}


def merchant_label(row: sqlite3.Row, household: set[str]) -> str:
    """Display merchant for a transaction row (masked for third-party persons)."""
    description = row["description_raw"]
    if looks_like_person_transfer(
        description,
        counterpart_doc_hash=row["counterpart_doc_hash"],
        counterpart_doc_type=row["counterpart_doc_type"],
        operation_type=row["operation_type"],
        household_hashes=household,
    ):
        return PERSON_LABEL
    merchant = row["merchant"] or row["description_clean"]
    if merchant:
        return (sanitize_text(merchant) or UNKNOWN_MERCHANT).upper()
    return clean_description(description)


def account_label(name: str | None, number_masked: str | None) -> str:
    label = " ".join(x for x in (name, number_masked) if x) or "(conta)"
    return sanitize_text(label) or "(conta)"


# --- people ---

# Every spending/listing query reads FROM this, so person/profile/account are
# always available as pe.*, p.*, a.*.
TX_PEOPLE_JOIN = (
    "LEFT JOIN accounts a ON a.id = t.account_id "
    "LEFT JOIN card_owners co ON co.account_id = t.account_id "
    "AND co.card_number = t.card_number "
    "LEFT JOIN people pe ON pe.id = COALESCE(co.person_id, a.owner_person_id) "
    "LEFT JOIN profiles p ON p.id = t.profile_id"
)
TX_FROM = "transactions t " + TX_PEOPLE_JOIN
PERSON_SQL = "COALESCE(pe.display_name, p.display_name, t.profile_id)"


@dataclass(frozen=True, slots=True)
class Filters:
    """Optional filters shared by the tools: profile ids and people (id or name)."""

    profiles: Sequence[str] | None = None
    people: Sequence[str] | None = None
    categories: Sequence[str] | None = None

    def sql(self) -> tuple[str, list[object]]:
        sql = ""
        params: list[object] = []
        if self.categories:
            cats = [x.strip().lower() for x in self.categories]
            sql += f" AND {category_match_sql(len(cats))}"
            params.extend(cats * 2)
        if self.profiles:
            sql += f" AND t.profile_id IN ({', '.join('?' * len(self.profiles))})"
            params.extend(self.profiles)
        if self.people:
            keys = [x.strip().lower() for x in self.people]
            marks = ", ".join("?" * len(keys))
            sql += (
                f" AND (lower({PERSON_SQL}) IN ({marks}) "
                f"OR lower(COALESCE(pe.id, t.profile_id)) IN ({marks}))"
            )
            params.extend(keys)
            params.extend(keys)
        return sql, params


def as_filters(f: Filters | Sequence[str] | None) -> Filters:
    """Accept the Phase 2 ``profiles`` list as well as ``Filters``."""
    if isinstance(f, Filters):
        return f
    return Filters(profiles=f)


# --- spending ---


def _spending_where(
    period: Period, today: date, filters: Filters | Sequence[str] | None
) -> tuple[str, list[object]]:
    end = min(period.end, today)
    sql = (
        "t.amount_cents < 0 AND t.excluded_reason IS NULL "
        "AND t.posted_date >= ? AND t.posted_date <= ?"
    )
    params: list[object] = [period.start.isoformat(), end.isoformat()]
    extra, extra_params = as_filters(filters).sql()
    return sql + extra, params + extra_params


@dataclass(frozen=True, slots=True)
class Bucket:
    key: str
    cents: int  # positive spending
    count: int


def spending_total(
    conn: sqlite3.Connection,
    period: Period,
    today: date,
    profiles: Filters | Sequence[str] | None = None,
) -> Bucket:
    where, params = _spending_where(period, today, profiles)
    row = conn.execute(
        f"SELECT COALESCE(-SUM(t.amount_cents), 0), COUNT(*) FROM {TX_FROM} WHERE {where}",  # noqa: S608
        params,
    ).fetchone()
    return Bucket("total", int(row[0]), int(row[1]))


def spending_by(
    conn: sqlite3.Connection,
    period: Period,
    today: date,
    group_by: GroupBy,
    profiles: Filters | Sequence[str] | None = None,
) -> list[Bucket]:
    """All buckets, largest spending first (callers cap and fold the tail)."""
    where, params = _spending_where(period, today, profiles)
    if group_by == "merchant":
        return _spending_by_merchant(conn, where, params)
    if group_by == "category":
        key_sql = parent_category_sql()
    elif group_by == "subcategory":
        key_sql = category_sql()
    elif group_by == "profile":
        key_sql = "COALESCE(p.display_name, t.profile_id)"
    elif group_by == "person":
        key_sql = PERSON_SQL
    elif group_by == "account":
        key_sql = "t.account_id"
    else:
        raise ValueError(f"unknown group_by: {group_by}")
    rows = conn.execute(
        f"SELECT {key_sql} AS k, -SUM(t.amount_cents) AS cents, COUNT(*) AS n "  # noqa: S608
        f"FROM {TX_FROM} WHERE {where} GROUP BY k",
        params,
    ).fetchall()
    if group_by == "account":
        labels = {
            r["id"]: account_label(r["name"], r["number_masked"])
            for r in conn.execute("SELECT id, name, number_masked FROM accounts")
        }
        buckets = [Bucket(labels.get(r["k"], "(conta)"), r["cents"], r["n"]) for r in rows]
    else:
        buckets = [Bucket(sanitize_text(str(r["k"])) or "?", r["cents"], r["n"]) for r in rows]
    return sorted(buckets, key=lambda b: (-b.cents, b.key))


def spending_by_month(
    conn: sqlite3.Connection,
    period: Period,
    today: date,
    filters: Filters | Sequence[str] | None = None,
) -> list[tuple[str, str, int, int]]:
    """(``YYYY-MM``, person, cents, count) for every month/person with spending."""
    where, params = _spending_where(period, today, filters)
    rows = conn.execute(
        f"SELECT substr(t.posted_date, 1, 7) AS m, {PERSON_SQL} AS who, "  # noqa: S608
        f"-SUM(t.amount_cents) AS cents, COUNT(*) AS n FROM {TX_FROM} WHERE {where} "
        "GROUP BY m, who ORDER BY m, who",
        params,
    ).fetchall()
    return [(r["m"], sanitize_text(str(r["who"])) or "?", r["cents"], r["n"]) for r in rows]


_LEGAL_SUFFIX_RE = re.compile(
    r"\b(ltda|s\.?\s?a\.?|me|epp|eireli|mei|comercio|com|instituicao de pagamento|"
    r"instituicao de pag|agencia de restaurantes online|tecnologia|brasil)\b\.?",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def merchant_group_key(label: str) -> str:
    """Grouping key so "99 FOOD LTDA", "99Food" and "99 FOOD" are one merchant."""
    folded = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().casefold()
    folded = _LEGAL_SUFFIX_RE.sub(" ", folded)
    return _NON_ALNUM_RE.sub("", folded) or folded


def _spending_by_merchant(
    conn: sqlite3.Connection, where: str, params: list[object]
) -> list[Bucket]:
    household = household_hashes(conn)
    totals: dict[str, list[int]] = {}
    labels: dict[str, str] = {}
    for row in conn.execute(
        "SELECT t.amount_cents, t.merchant, t.description_clean, t.description_raw, "  # noqa: S608
        "t.counterpart_doc_hash, t.counterpart_doc_type, t.operation_type "
        f"FROM {TX_FROM} WHERE {where}",
        params,
    ):
        label = merchant_label(row, household)
        key = label if label == PERSON_LABEL else merchant_group_key(label)
        # Display the shortest variant ("99FOOD" rather than "99 FOOD LTDA").
        if key not in labels or len(label) < len(labels[key]):
            labels[key] = label
        acc = totals.setdefault(key, [0, 0])
        acc[0] -= row["amount_cents"]
        acc[1] += 1
    buckets = [Bucket(labels[k], v[0], v[1]) for k, v in totals.items()]
    return sorted(buckets, key=lambda b: (-b.cents, b.key))


def flagged_total(
    conn: sqlite3.Connection,
    period: Period,
    today: date,
    flag: str,
    filters: Filters | Sequence[str] | None = None,
) -> Bucket:
    """Rows the dedupe left in place but flagged for review (``review_flag``).

    Amount is the absolute value (unmatched bill payments are debits that still
    count as spending; unmatched refunds are credits).
    """
    extra, extra_params = as_filters(filters).sql()
    row = conn.execute(
        f"SELECT COALESCE(SUM(abs(t.amount_cents)), 0), COUNT(*) FROM {TX_FROM} "  # noqa: S608
        "WHERE t.review_flag = ? AND t.excluded_reason IS NULL "
        f"AND t.posted_date >= ? AND t.posted_date <= ?{extra}",
        [flag, period.start.isoformat(), min(period.end, today).isoformat(), *extra_params],
    ).fetchone()
    return Bucket(flag, int(row[0]), int(row[1]))


# --- excluded rows ---


@dataclass(frozen=True, slots=True)
class ExcludedTotal:
    reason: str
    out_cents: int  # positive: sum of the excluded debits
    in_cents: int  # positive: sum of the excluded credits
    count: int


def _excluded_where(
    period: Period, reason: str | None, filters: Filters
) -> tuple[str, list[object]]:
    sql = "t.excluded_reason IS NOT NULL AND t.posted_date >= ? AND t.posted_date <= ?"
    params: list[object] = [period.start.isoformat(), period.end.isoformat()]
    if reason:
        sql += " AND t.excluded_reason = ?"
        params.append(reason)
    extra, extra_params = filters.sql()
    return sql + extra, params + extra_params


def excluded_totals(
    conn: sqlite3.Connection, period: Period, reason: str | None, filters: Filters
) -> list[ExcludedTotal]:
    where, params = _excluded_where(period, reason, filters)
    return [
        ExcludedTotal(r[0], int(r[1]), int(r[2]), int(r[3]))
        for r in conn.execute(
            "SELECT t.excluded_reason, "  # noqa: S608
            "COALESCE(-SUM(CASE WHEN t.amount_cents < 0 THEN t.amount_cents END), 0), "
            "COALESCE(SUM(CASE WHEN t.amount_cents > 0 THEN t.amount_cents END), 0), COUNT(*) "
            f"FROM {TX_FROM} WHERE {where} GROUP BY t.excluded_reason ORDER BY t.excluded_reason",
            params,
        )
    ]


def excluded_rows(
    conn: sqlite3.Connection, period: Period, reason: str | None, filters: Filters, limit: int
) -> list[sqlite3.Row]:
    """Newest first, at most ``limit``."""
    where, params = _excluded_where(period, reason, filters)
    return conn.execute(
        f"SELECT t.*, a.name AS account_name, a.number_masked AS account_number, "  # noqa: S608
        f"{PERSON_SQL} AS person FROM {TX_FROM} WHERE {where} "
        "ORDER BY t.posted_date DESC, t.id LIMIT ?",
        [*params, limit],
    ).fetchall()


# --- individual rows ---


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def find_rows(
    conn: sqlite3.Connection,
    period: Period,
    *,
    query: str | None,
    category: str | None,
    profiles: Filters | Sequence[str] | None,
    limit: int,
) -> tuple[list[sqlite3.Row], int]:
    """Matching rows (newest first, at most ``limit``) and the total match count.

    Includes excluded rows and future-dated rows (flagged in the output).
    """
    sql = "t.posted_date >= ? AND t.posted_date <= ?"
    params: list[object] = [period.start.isoformat(), period.end.isoformat()]
    if query:
        pattern = f"%{_like_escape(query.lower())}%"
        sql += (
            " AND (lower(COALESCE(t.description_raw, '')) LIKE ? ESCAPE '\\' "
            "OR lower(COALESCE(t.merchant, '')) LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern])
    if category:
        sql += f" AND {category_match_sql(1)}"
        params.extend([category.strip().lower()] * 2)
    extra, extra_params = as_filters(profiles).sql()
    sql += extra
    params.extend(extra_params)
    total = int(
        conn.execute(f"SELECT COUNT(*) FROM {TX_FROM} WHERE {sql}", params).fetchone()[0]  # noqa: S608
    )
    rows = conn.execute(
        f"SELECT t.*, {category_sql()} AS cat, a.name AS account_name, "  # noqa: S608
        "a.number_masked AS account_number, COALESCE(p.display_name, t.profile_id) AS profile, "
        f"{PERSON_SQL} AS person FROM {TX_FROM} "
        f"WHERE {sql} ORDER BY t.posted_date DESC, t.id LIMIT ?",
        [*params, limit],
    ).fetchall()
    return rows, total


# --- cards ---


def card_accounts(conn: sqlite3.Connection, account: str | None = None) -> list[sqlite3.Row]:
    """Credit card accounts; ``account`` filters by id, name/number or owner substring."""
    rows = conn.execute(
        "SELECT a.id, a.name, a.number_masked, i.profile_id, "
        "COALESCE(pe.display_name, p.display_name, i.profile_id) AS owner FROM accounts a "
        "LEFT JOIN items i ON i.id = a.item_id LEFT JOIN people pe ON pe.id = a.owner_person_id "
        "LEFT JOIN profiles p ON p.id = i.profile_id "
        "WHERE a.kind = 'credit_card' ORDER BY a.name, a.id"
    ).fetchall()
    if not account:
        return rows
    needle = account.strip().lower()
    return [
        r
        for r in rows
        if r["id"] == account.strip()
        or needle in f"{r['name'] or ''} {r['number_masked'] or ''} {r['owner'] or ''}".lower()
    ]


def card_purchases_by_card(conn: sqlite3.Connection, ids: Sequence[str]) -> list[sqlite3.Row]:
    """Purchases among the transactions ``ids`` per card used (additional cards)."""
    return conn.execute(
        f"SELECT t.card_number, {PERSON_SQL} AS person, "  # noqa: S608 - constant SQL
        "-SUM(t.amount_cents) AS cents, COUNT(*) AS n "
        f"FROM {TX_FROM} WHERE t.id IN (SELECT value FROM json_each(?)) "
        "AND t.amount_cents < 0 AND t.excluded_reason IS NULL "
        "GROUP BY t.card_number, person ORDER BY cents DESC",
        (json.dumps(list(ids)),),
    ).fetchall()


def card_bill_items(conn: sqlite3.Connection, ids: Sequence[str]) -> list[sqlite3.Row]:
    """The transactions ``ids`` with the person who used the card, oldest first."""
    return conn.execute(
        f"SELECT t.*, {category_sql()} AS cat, {PERSON_SQL} AS person "  # noqa: S608
        f"FROM {TX_FROM} WHERE t.id IN (SELECT value FROM json_each(?)) "
        "ORDER BY t.posted_date, t.id",
        (json.dumps(list(ids)),),
    ).fetchall()


def card_transactions(conn: sqlite3.Connection, account_id: str) -> list[CardTx]:
    return [
        CardTx(
            id=r["id"],
            posted_date=date.fromisoformat(r["posted_date"]),
            amount_cents=r["amount_cents"],
            operation_type=r["operation_type"],
            provider_category=r["provider_category"],
            excluded_reason=r["excluded_reason"],
            bill_month=r["bill_month"],
            bill_id=r["bill_id"],
        )
        for r in conn.execute(
            "SELECT id, posted_date, amount_cents, operation_type, provider_category, "
            "excluded_reason, bill_month, bill_id FROM transactions WHERE account_id = ?",
            (account_id,),
        )
    ]


def closed_bills(conn: sqlite3.Connection, account_id: str) -> list[ClosedBill]:
    return [
        ClosedBill(
            id=r["id"],
            closing_date=date.fromisoformat(r["closing_date"]) if r["closing_date"] else None,
            due_date=date.fromisoformat(r["due_date"]),
            total_cents=r["total_cents"],
        )
        for r in conn.execute(
            "SELECT id, closing_date, due_date, total_cents FROM bills WHERE account_id = ? "
            "ORDER BY due_date DESC",
            (account_id,),
        )
    ]


def bill_payments_total(conn: sqlite3.Connection, bill_id: str) -> tuple[int, int]:
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0), COUNT(*) FROM bill_payments WHERE bill_id = ?",
        (bill_id,),
    ).fetchone()
    return int(row[0]), int(row[1])


def bills_due(conn: sqlite3.Connection, start: date, end: date) -> list[sqlite3.Row]:
    """Closed card bills due from ``start`` to ``end``, with what was paid, soonest first."""
    return conn.execute(
        "SELECT b.id, b.account_id, b.due_date, b.closing_date, b.total_cents, "
        "b.minimum_payment_cents, a.name, a.number_masked, "
        "COALESCE(pe.display_name, p.display_name, i.profile_id) AS owner, "
        "(SELECT COALESCE(SUM(amount_cents), 0) FROM bill_payments bp "
        "WHERE bp.bill_id = b.id) AS paid_cents "
        "FROM bills b JOIN accounts a ON a.id = b.account_id "
        "LEFT JOIN items i ON i.id = a.item_id LEFT JOIN people pe ON pe.id = a.owner_person_id "
        "LEFT JOIN profiles p ON p.id = i.profile_id "
        "WHERE b.due_date BETWEEN ? AND ? ORDER BY b.due_date, a.name",
        (start.isoformat(), end.isoformat()),
    ).fetchall()


def bill_purchases_by_person(conn: sqlite3.Connection, bill_id: str) -> list[sqlite3.Row]:
    """Purchases on a closed bill per person, from the transactions the bank put on it."""
    return conn.execute(
        f"SELECT {PERSON_SQL} AS person, -SUM(t.amount_cents) AS cents, "  # noqa: S608
        "COUNT(*) AS n "
        f"FROM {TX_FROM} WHERE t.bill_id = ? AND t.amount_cents < 0 "
        "AND t.excluded_reason IS NULL "
        "GROUP BY person ORDER BY cents DESC",
        (bill_id,),
    ).fetchall()
