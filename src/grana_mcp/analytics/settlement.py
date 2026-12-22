"""Spending of each person on the card holder's additional cards, and the settlement
of the people who pay it back.

Per closed bill, a person's share is the purchases made on their cards (and the ones
moved to them with a split), minus their refunds. The holder (owner of the card
account) pays the bill. By default that is just spending (family members are often
dependents); only people marked with ``pays_back`` owe it. Their repayments come from:

* a credit into the holder's accounts from the person's own document
  (``household_docs``), also when the dedupe excluded it as an internal transfer;
* when the person has no document registered, a transfer equal to what a bill owed
  (± ``AMOUNT_TOLERANCE_CENTS``) up to ``REPAY_WINDOW_DAYS`` after its closing;
* a manual record (``card_settlements``): an amount, or everything up to a date.

Repayments pay the oldest bills first; what is left over is credit for the next one.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from grana_mcp.analytics import forecast, queries
from grana_mcp.analytics.card_bill import PAYMENT_CATEGORY, PAYMENT_OPERATION
from grana_mcp.analytics.periods import shift_month
from grana_mcp.money import format_brl
from grana_mcp.privacy.redact import sanitize_text
from grana_mcp.store.db import now_utc

AMOUNT_TOLERANCE_CENTS = 100
REPAY_WINDOW_DAYS = 45
OVERDUE_GRACE_DAYS = 7
MAX_NOTE = 80
MAX_CENTS = 100_000_000_00
TRANSFER_OPERATIONS = frozenset({"PIX", "TED", "DOC"})
COUNTED_EXCLUSIONS = (None, "refund_pair")

BY_DOCUMENT = "documento"
BY_AMOUNT = "valor"
MANUAL = "manual"
CLEARED = "zerado"


class SettlementError(ValueError):
    """Invalid input (message is safe to show)."""


@dataclass
class BillShare:
    bill_id: str
    account: str
    closing: date
    due: date
    purchases_cents: int = 0
    refunds_cents: int = 0
    count: int = 0
    paid_cents: int = 0

    @property
    def owed_cents(self) -> int:
        return self.purchases_cents - self.refunds_cents

    @property
    def open_cents(self) -> int:
        return max(self.owed_cents - self.paid_cents, 0)


@dataclass(frozen=True, slots=True)
class Repayment:
    when: date
    cents: int | None  # None: everything owed up to ``when`` is settled
    how: str
    note: str | None = None


@dataclass
class Settlement:
    person: str
    name: str
    holders: list[str]
    bills: list[BillShare] = field(default_factory=list)
    repayments: list[Repayment] = field(default_factory=list)
    credit_cents: int = 0
    has_document: bool = False
    pays_back: bool = False

    @property
    def balance_cents(self) -> int:
        return sum(b.open_cents for b in self.bills) - self.credit_cents

    def overdue(self, today: date) -> BillShare | None:
        """Oldest bill still open more than ``OVERDUE_GRACE_DAYS`` after its due date."""
        if not self.pays_back:
            return None
        return next(
            (
                b
                for b in self.bills
                if b.open_cents and b.due + timedelta(days=OVERDUE_GRACE_DAYS) < today
            ),
            None,
        )


# --- pure parts ---


def fingerprint(r: sqlite3.Row | dict[str, object]) -> str:
    """Stable key of a card purchase. Installments of one purchase share it: same card,
    amount, count, description and month of the first installment."""
    n, total = r["installment_number"], r["installment_total"]
    head = f"{r['account_id']}|{r['card_number'] or ''}|{r['amount_cents']}"
    if isinstance(n, int) and isinstance(total, int) and total > 1 and n >= 1:
        posted = date.fromisoformat(str(r["posted_date"]))
        y, m = shift_month(posted.year, posted.month, 1 - n)
        desc = queries.clean_description(str(r["description_raw"] or ""))
        return f"{head}|{y:04d}-{m:02d}|{total}|{desc}"
    return f"{head}|{r['posted_date']}|{r['description_raw'] or ''}"


def shares(
    amount_cents: int, default_person: str, splits: list[tuple[str, int]]
) -> list[tuple[str, int]]:
    """(person, positive cents) of a card row: the splits first, the rest to the card user."""
    left = abs(amount_cents)
    out = []
    for person, cents in splits:
        take = min(cents, left)
        if take:
            out.append((person, take))
            left -= take
    if left:
        out.append((default_person, left))
    return out


def allocate(s: Settlement) -> None:
    """Apply the repayments to the oldest open bills; the rest becomes credit."""
    events: list[tuple[date, int, BillShare | Repayment]] = [(b.closing, 0, b) for b in s.bills]
    events += [(r.when, 1, r) for r in s.repayments]
    seen: list[BillShare] = []
    credit = 0
    for _, _, e in sorted(events, key=lambda x: (x[0], x[1])):
        if isinstance(e, BillShare):
            seen.append(e)
            if e.owed_cents < 0:
                credit -= e.owed_cents
            amount = credit
            credit = 0
        elif e.cents is None:
            for b in seen:
                b.paid_cents = max(b.owed_cents, 0)
            credit = 0
            continue
        else:
            amount = e.cents
        for b in seen:
            take = min(b.open_cents, amount)
            b.paid_cents += take
            amount -= take
        credit += amount
    s.credit_cents = credit


def _is_transfer(op: str | None) -> bool:
    op = (op or "").upper()
    return op in TRANSFER_OPERATIONS or op.startswith("TRANSFERENCIA")


def _is_payment(r: sqlite3.Row) -> bool:
    return (
        r["excluded_reason"] == "card_bill_payment"
        or (r["operation_type"] or "").upper() == PAYMENT_OPERATION
        or (r["provider_category"] or "").strip().lower() == PAYMENT_CATEGORY
    )


# --- data ---


def _splits(conn: sqlite3.Connection) -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for r in conn.execute("SELECT fingerprint, person_id, cents FROM card_splits ORDER BY rowid"):
        out[r[0]].append((r[1], r[2]))
    return out


class Cards:
    """Who pays each account and whose share each card row is."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.names = {
            r[0]: sanitize_text(r[1], 40) or r[0]
            for r in conn.execute("SELECT id, display_name FROM people")
        }
        item_owner = forecast.item_owner(conn)
        self.holders: dict[str, str | None] = {}
        for a in conn.execute("SELECT id, item_id, owner_person_id FROM accounts"):
            holder = a[2] or item_owner.get(a[1])
            self.holders[a[0]] = holder if holder in self.names else None
        self.splits = _splits(conn)
        self.rows = {
            r["id"]: r
            for r in conn.execute(
                "SELECT t.id, t.account_id, t.card_number, t.posted_date, t.amount_cents, "
                "t.description_raw, t.installment_number, t.installment_total, "
                "t.excluded_reason, t.excluded_pair_id, co.person_id AS card_person "
                "FROM transactions t JOIN accounts a ON a.id = t.account_id "
                "LEFT JOIN card_owners co ON co.account_id = t.account_id "
                "AND co.card_number = t.card_number WHERE a.kind = 'credit_card'"
            )
        }

    def user(self, tx_id: str) -> str | None:
        r = self.rows[tx_id]
        return r["card_person"] or self.holders.get(r["account_id"])

    def shares(self, tx_id: str) -> list[tuple[str, int]]:
        """(person, positive cents) of a card row. A refund paired with its purchase
        follows the purchase's split."""
        r = self.rows[tx_id]
        source = r
        if r["amount_cents"] > 0 and r["excluded_reason"] == "refund_pair":
            source = self.rows.get(r["excluded_pair_id"], r)
        user = self.user(tx_id)
        if user is None:
            return []
        return shares(r["amount_cents"], user, self.splits.get(fingerprint(source), []))

    def split_rows(self) -> dict[str, list[tuple[str, int]]]:
        """Shares of every card row touched by a split, by transaction id."""
        return {
            tx_id: self.shares(tx_id)
            for tx_id, r in self.rows.items()
            if self.splits and fingerprint(r) in self.splits
        }


def _bill_rows(conn: sqlite3.Connection, today: date) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT t.id, t.account_id, t.posted_date, t.amount_cents, t.description_raw, "
        "t.description_clean, t.merchant, t.counterpart_doc_hash, t.counterpart_doc_type, "
        "t.installment_number, t.installment_total, t.card_number, t.operation_type, "
        "t.provider_category, t.excluded_reason, b.id AS bill_id, "
        "COALESCE(b.closing_date, b.due_date) AS closing, b.due_date, a.name, "
        "a.number_masked, co.person_id AS card_person "
        "FROM transactions t JOIN bills b ON b.id = t.bill_id AND b.account_id = t.account_id "
        "JOIN accounts a ON a.id = t.account_id "
        "LEFT JOIN card_owners co ON co.account_id = t.account_id "
        "AND co.card_number = t.card_number "
        "WHERE a.kind = 'credit_card' AND COALESCE(b.closing_date, b.due_date) <= ? "
        "ORDER BY closing, t.posted_date, t.id",
        (today.isoformat(),),
    ).fetchall()


def _credits(conn: sqlite3.Connection, today: date) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT t.id, t.account_id, t.posted_date, t.amount_cents, t.operation_type, "
        "t.counterpart_doc_type, h.doc_hash AS known_doc, h.person_id AS doc_person "
        "FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "LEFT JOIN household_docs h ON h.doc_hash = t.counterpart_doc_hash "
        "WHERE a.kind != 'credit_card' AND t.amount_cents > 0 AND t.posted_date <= ? "
        "AND (t.excluded_reason IS NULL OR t.excluded_reason = 'internal_transfer') "
        "ORDER BY t.posted_date, t.id",
        (today.isoformat(),),
    ).fetchall()


def compute(conn: sqlite3.Connection, today: date) -> tuple[list[Settlement], list[str]]:
    """Settlement of every person who owes the holder of a card, and warnings."""
    cards = Cards(conn)
    by_person: dict[str, Settlement] = {}
    bills: dict[tuple[str, str], BillShare] = {}
    first_purchase: dict[str, str] = {}
    no_card: dict[str, int] = defaultdict(int)
    no_holder: set[str] = set()
    rows = _bill_rows(conn, today)
    for r in rows:
        if _is_payment(r) or r["excluded_reason"] not in COUNTED_EXCLUSIONS:
            continue
        holder = cards.holders.get(r["account_id"])
        if holder is None:
            if r["card_person"]:
                no_holder.add(queries.account_label(r["name"], r["number_masked"]))
            continue
        for person, cents in cards.shares(r["id"]):
            if person == holder:
                continue
            s = by_person.setdefault(person, Settlement(person, cards.names[person], []))
            if holder not in s.holders:
                s.holders.append(holder)
            key = (person, r["bill_id"])
            if key not in bills:
                bills[key] = BillShare(
                    r["bill_id"],
                    queries.account_label(r["name"], r["number_masked"]),
                    date.fromisoformat(r["closing"]),
                    date.fromisoformat(r["due_date"]),
                )
                s.bills.append(bills[key])
            b = bills[key]
            if r["amount_cents"] < 0:
                b.purchases_cents += cents
                b.count += 1
                first_purchase[person] = min(first_purchase.get(person, "9"), r["posted_date"])
            else:
                b.refunds_cents += cents
    debtor_accounts = {
        r["account_id"]
        for r in rows
        if r["card_person"] and r["card_person"] != cards.holders.get(r["account_id"])
    }
    for r in rows:
        if r["account_id"] in debtor_accounts and not r["card_number"] and r["amount_cents"] < 0:
            no_card[queries.account_label(r["name"], r["number_masked"])] += 1
    warnings = [
        f"O {acc} não tem dono definido: rode 'grana-mcp account assign' para separar o "
        "acerto dos cartões."
        for acc in sorted(no_holder)
    ]
    warnings += [
        f"{n} compra(s) do {acc} sem o final do cartão nas faturas fechadas ficaram com o "
        "titular: o banco não informou qual cartão foi usado."
        for acc, n in sorted(no_card.items())
    ]
    if not by_person:
        return [], warnings
    pays_back = {r[0] for r in conn.execute("SELECT id FROM people WHERE pays_back = 1")}
    with_doc = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT person_id FROM household_docs WHERE person_id IS NOT NULL"
        )
    }
    credits = _credits(conn, today)
    claimed: set[str] = set()
    for s in sorted(by_person.values(), key=lambda s: s.person):
        s.pays_back = s.person in pays_back
        if not s.pays_back:
            continue
        s.has_document = s.person in with_doc
        first = min([str(b.closing) for b in s.bills] + [first_purchase.get(s.person, "9")])
        mine = [
            c
            for c in credits
            if cards.holders.get(c["account_id"]) in s.holders and c["posted_date"] >= first
        ]
        if s.has_document:
            for c in mine:
                if c["doc_person"] == s.person:
                    claimed.add(c["id"])
                    s.repayments.append(
                        Repayment(
                            date.fromisoformat(c["posted_date"]), c["amount_cents"], BY_DOCUMENT
                        )
                    )
        else:
            _match_by_amount(s, mine, claimed)
        for m in conn.execute(
            "SELECT date, cents, note FROM card_settlements WHERE person_id = ? ORDER BY date, id",
            (s.person,),
        ):
            s.repayments.append(
                Repayment(date.fromisoformat(m[0]), m[1], MANUAL if m[1] else CLEARED, m[2])
            )
        s.repayments.sort(key=lambda x: x.when)
        allocate(s)
    return sorted(by_person.values(), key=lambda s: (s.name, s.person)), warnings


def _match_by_amount(s: Settlement, credits: list[sqlite3.Row], claimed: set[str]) -> None:
    for b in sorted(s.bills, key=lambda b: b.closing):
        if b.owed_cents <= 0:
            continue
        end = b.closing + timedelta(days=REPAY_WINDOW_DAYS)
        found = [
            c
            for c in credits
            if c["id"] not in claimed
            and c["known_doc"] is None
            and c["counterpart_doc_type"] == "CPF"
            and _is_transfer(c["operation_type"])
            and b.closing <= date.fromisoformat(c["posted_date"]) <= end
            and abs(c["amount_cents"] - b.owed_cents) <= AMOUNT_TOLERANCE_CENTS
        ]
        if found:
            c = found[0]
            claimed.add(c["id"])
            s.repayments.append(
                Repayment(date.fromisoformat(c["posted_date"]), c["amount_cents"], BY_AMOUNT)
            )


def bill_items(
    conn: sqlite3.Connection, s: Settlement, bill_id: str
) -> list[tuple[sqlite3.Row, int, str]]:
    """(row, cents of the person, merchant) of a bill's rows that are (partly) the
    person's, oldest first."""
    cards = Cards(conn)
    household = queries.household_hashes(conn)
    out = []
    for r in conn.execute(
        "SELECT * FROM transactions WHERE bill_id = ? ORDER BY posted_date, id", (bill_id,)
    ):
        if _is_payment(r) or r["excluded_reason"] not in COUNTED_EXCLUSIONS:
            continue
        part = sum(c for p, c in cards.shares(r["id"]) if p == s.person)
        if part:
            out.append((r, part, queries.merchant_label(r, household)))
    return out


def upcoming_installments(conn: sqlite3.Connection, today: date, person: str) -> dict[str, int]:
    """Card installments of ``person`` in the next months: {"YYYY-MM": cents}."""
    out: dict[str, int] = defaultdict(int)
    splits = Cards(conn).split_rows()
    for who, c in forecast.card_installments(conn, today, person, splits):
        if who == person:
            for month, cents in c.by_month.items():
                out[month] += cents
    return dict(sorted(out.items()))


# --- writes ---


def _person(conn: sqlite3.Connection, ref: str) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute(
        "SELECT id, display_name FROM people WHERE id = lower(?) OR lower(display_name) = lower(?)",
        (ref.strip(), ref.strip()),
    ).fetchone()
    if row is None:
        raise SettlementError(f"Pessoa '{sanitize_text(ref, 32)}' não encontrada.")
    return row


def _cents(value: float | None) -> int | None:
    if value is None:
        return None
    try:
        cents = round(float(value) * 100)
    except (TypeError, ValueError):
        raise SettlementError("Valor inválido.") from None
    if not 0 < cents <= MAX_CENTS:
        raise SettlementError("O valor deve ser maior que zero.")
    return cents


def record_repayment(
    conn: sqlite3.Connection,
    person: str,
    today: date,
    amount: float | None = None,
    when: str | None = None,
    clear: bool = False,
    note: str | None = None,
) -> str:
    """Manual repayment of ``amount`` reais, or (``clear``) everything owed up to ``when``."""
    who = _person(conn, person)
    cents = _cents(amount)
    if (cents is None) == (not clear):
        raise SettlementError("Informe o valor devolvido ou peça para zerar o saldo.")
    try:
        day = date.fromisoformat(when.strip()) if when else today
    except ValueError:
        raise SettlementError("A data deve ser AAAA-MM-DD.") from None
    if day > today:
        raise SettlementError("A data não pode ser no futuro.")
    conn.execute("UPDATE people SET pays_back = 1 WHERE id = ?", (who["id"],))
    conn.execute(
        "INSERT INTO card_settlements (person_id, date, cents, note, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            who["id"],
            day.isoformat(),
            cents,
            sanitize_text(note, MAX_NOTE) if note else None,
            now_utc(),
        ),
    )
    conn.commit()
    name = sanitize_text(who["display_name"], 40)
    if cents is None:
        return f"Acerto dos cartões de {name} zerado até {day.strftime('%d/%m/%Y')}."
    return f"Devolução de {format_brl(cents)} de {name} em {day.strftime('%d/%m/%Y')} registrada."


def set_pays_back(conn: sqlite3.Connection, person: str, pays_back: bool = True) -> str:
    """Mark whether ``person`` pays the holder back for their card spending."""
    who = _person(conn, person)
    conn.execute("UPDATE people SET pays_back = ? WHERE id = ?", (int(pays_back), who["id"]))
    conn.commit()
    name = sanitize_text(who["display_name"], 40)
    if pays_back:
        return f"{name} devolve o que gasta nos cartões: o grana passa a mostrar o acerto."
    return f"{name} não devolve o que gasta nos cartões: o grana mostra só o gasto."


def set_expected_card_spending(conn: sqlite3.Connection, person: str, amount: float) -> str:
    """Expected card spending of ``person`` per bill, in reais; 0 removes it."""
    who = _person(conn, person)
    cents = _cents(amount) if amount else None
    conn.execute("UPDATE people SET expected_card_cents = ? WHERE id = ?", (cents, who["id"]))
    conn.commit()
    name = sanitize_text(who["display_name"], 40)
    if cents is None:
        return f"{name} sem gasto esperado nos cartões: o grana compara com as faturas anteriores."
    return f"Gasto esperado de {name} nos cartões: {format_brl(cents)} por fatura."


def split_purchase(
    conn: sqlite3.Connection, transaction_id: str, person: str, amount: float | None = None
) -> str:
    """Move ``amount`` reais (default: all) of a card purchase to ``person``; ``person``
    '-' undoes every split of the purchase."""
    row = conn.execute(
        "SELECT t.*, a.kind FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE t.id = ?",
        (transaction_id.strip(),),
    ).fetchone()
    if row is None:
        raise SettlementError("Transação não encontrada (use o id de find_transactions).")
    if row["kind"] != "credit_card":
        raise SettlementError("Só compras de cartão de crédito podem ser reatribuídas.")
    fp = fingerprint(row)
    if person.strip() == "-":
        n = conn.execute("DELETE FROM card_splits WHERE fingerprint = ?", (fp,)).rowcount
        conn.commit()
        return f"{n} divisão(ões) desfeita(s): a compra volta para quem usou o cartão."
    who = _person(conn, person)
    total = abs(row["amount_cents"])
    cents = _cents(amount) or total
    others = conn.execute(
        "SELECT COALESCE(SUM(cents), 0) FROM card_splits WHERE fingerprint = ? AND person_id != ?",
        (fp, who["id"]),
    ).fetchone()[0]
    if cents + others > total:
        raise SettlementError("As partes somam mais que o valor da compra.")
    label = f"{row['posted_date']} {queries.clean_description(row['description_raw'])}"
    conn.execute(
        "INSERT INTO card_splits (fingerprint, person_id, cents, label, created_at) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(fingerprint, person_id) DO UPDATE SET "
        "cents = excluded.cents, label = excluded.label",
        (fp, who["id"], cents, sanitize_text(label, MAX_NOTE), now_utc()),
    )
    conn.commit()
    each = " por parcela" if (row["installment_total"] or 0) > 1 else ""
    return (
        f"{format_brl(cents)}{each} da compra passam para {sanitize_text(who['display_name'], 40)}."
    )
