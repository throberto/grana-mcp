"""Open credit card bill (pure functions, no I/O).

Pluggy's ``GET /bills`` only returns closed bills. When the card's transactions
carry the bill month the bank forecasts (``bill_month``), the open bill is the
earliest month among purchases made after the last closing that are not on a
closed bill yet, and it holds every transaction of that month not on a closed
bill (future-dated installments included). Transactions without a month follow
the date rules below.

Without a bill month, the open bill is estimated by date:

* purchases: debits (``amount_cents < 0``) with
  ``last_closing <= posted_date <= today``. Inclusive on the closing day:
  installments dated on the closing day belong to the new bill;
* credits: credits (``amount_cents > 0``) with ``last_closing < posted_date <= today``,
  EXCEPT the one that settled the previous bill (amount equal to the previous
  bill's total, ±1 cent). The rest are early payments ("antecipações") or
  refunds/other credits;
* estimate = purchases - early payments - other credits;
* scheduled: debits dated after ``today`` (future installments), per month.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

SETTLEMENT_TOLERANCE_CENTS = 1
PAYMENT_OPERATION = "PAGAMENTO_FATURA"
PAYMENT_CATEGORY = "credit card payment"

CAVEAT_ESTIMATE = "Estimativa: o valor oficial só existe quando a fatura fecha."
CAVEAT_FORECAST = (
    "Valor pelo mês de fatura que o banco informa em cada compra; ainda pode mudar até "
    "o fechamento (compras novas, estornos)."
)
CAVEATS_BASE = (
    "Compras via NuPay (Nubank) ou outras linhas de crédito separadas (ex.: 'Limite "
    "Nupay') podem não aparecer como transações do Open Finance.",
    "Compras recentes podem ainda não ter chegado (o Meu Pluggy atualiza a cada 24 h).",
)


@dataclass(frozen=True, slots=True)
class CardTx:
    id: str
    posted_date: date
    amount_cents: int  # internal convention: purchase < 0, payment/refund > 0
    operation_type: str | None = None
    provider_category: str | None = None
    excluded_reason: str | None = None  # set by pipeline/dedupe.py
    bill_month: str | None = None
    bill_id: str | None = None

    @property
    def is_payment(self) -> bool:
        return (
            self.excluded_reason == "card_bill_payment"
            or (self.operation_type or "").upper() == PAYMENT_OPERATION
            or (self.provider_category or "").strip().lower() == PAYMENT_CATEGORY
        )


@dataclass(frozen=True, slots=True)
class ClosedBill:
    id: str
    closing_date: date | None
    due_date: date
    total_cents: int


@dataclass
class OpenBillEstimate:
    closing_date: date | None
    previous_bill_id: str | None
    previous_bill_total_cents: int | None
    previous_bill_payment_id: str | None
    previous_bill_payment_date: date | None
    purchases_cents: int = 0
    n_purchases: int = 0
    early_payments_cents: int = 0
    n_early_payments: int = 0
    other_credits_cents: int = 0
    n_other_credits: int = 0
    estimated_cents: int | None = None
    bill_month: str | None = None  # set when the bank's forecast month was used
    item_ids: list[str] = field(default_factory=list)
    scheduled_by_month: dict[str, tuple[int, int]] = field(default_factory=dict)
    caveats: list[str] = field(default_factory=list)


def last_closed_bill(bills: Iterable[ClosedBill], today: date) -> ClosedBill | None:
    """Most recent bill with a closing date on or before ``today``."""
    closed = [b for b in bills if b.closing_date is not None and b.closing_date <= today]
    return max(closed, key=lambda b: (b.closing_date or date.min, b.due_date), default=None)


def scheduled_by_month(
    txs: Iterable[CardTx], today: date, open_month: str | None = None
) -> dict[str, tuple[int, int]]:
    """Debits billed after the open bill: ``{"YYYY-MM": (cents, count)}``, cents positive.

    With ``open_month``, keyed by the bank's bill month for the transactions that
    have one; otherwise debits dated after ``today``, keyed by date.
    """
    out: dict[str, tuple[int, int]] = {}
    for t in txs:
        if t.amount_cents >= 0 or t.bill_id:
            continue
        if open_month and t.bill_month:
            key = t.bill_month if t.bill_month > open_month else None
        else:
            key = t.posted_date.strftime("%Y-%m") if t.posted_date > today else None
        if key:
            cents, n = out.get(key, (0, 0))
            out[key] = (cents - t.amount_cents, n + 1)
    return dict(sorted(out.items()))


def estimate_open_bill(
    txs: Iterable[CardTx], bills: Iterable[ClosedBill], today: date
) -> OpenBillEstimate:
    txs = list(txs)
    previous = last_closed_bill(bills, today)
    est = OpenBillEstimate(
        closing_date=previous.closing_date if previous else None,
        previous_bill_id=previous.id if previous else None,
        previous_bill_total_cents=previous.total_cents if previous else None,
        previous_bill_payment_id=None,
        previous_bill_payment_date=None,
        caveats=list(CAVEATS_BASE),
    )
    if previous is None or previous.closing_date is None:
        est.scheduled_by_month = scheduled_by_month(txs, today)
        est.caveats[:0] = [
            "Nenhuma fatura fechada com data de fechamento: não dá para estimar a fatura aberta.",
            CAVEAT_ESTIMATE,
        ]
        return est
    closing = previous.closing_date
    open_month = min(
        (
            t.bill_month
            for t in txs
            if t.bill_month and not t.bill_id and t.amount_cents < 0
            and closing < t.posted_date <= today
        ),
        default=None,
    )  # fmt: skip
    est.bill_month = open_month
    est.scheduled_by_month = scheduled_by_month(txs, today, open_month)
    est.caveats.insert(0, CAVEAT_FORECAST if open_month else CAVEAT_ESTIMATE)

    def in_open_bill(t: CardTx) -> bool:
        if open_month and t.bill_month:
            return t.bill_month == open_month and not t.bill_id
        if t.amount_cents < 0:
            return closing <= t.posted_date <= today
        return closing < t.posted_date <= today

    members = sorted((t for t in txs if in_open_bill(t)), key=lambda t: (t.posted_date, t.id))
    credits = [t for t in members if t.amount_cents > 0]
    # The payment of the previous bill may itself be listed on that bill.
    settlement = next(
        (
            t
            for t in sorted(txs, key=lambda t: (t.posted_date, t.id))
            if t.amount_cents > 0
            and closing < t.posted_date <= today
            and abs(t.amount_cents - previous.total_cents) <= SETTLEMENT_TOLERANCE_CENTS
        ),
        None,
    )
    if settlement is not None:
        est.previous_bill_payment_id = settlement.id
        est.previous_bill_payment_date = settlement.posted_date
    elif previous.total_cents > 0:
        est.caveats.insert(
            0,
            "O pagamento da fatura anterior não foi encontrado; todos os créditos após o "
            "fechamento foram descontados (a estimativa pode estar baixa).",
        )

    for t in members:
        if t.amount_cents < 0:
            est.purchases_cents -= t.amount_cents
            est.n_purchases += 1
    for t in credits:
        if settlement is not None and t.id == settlement.id:
            continue
        if t.is_payment:
            est.early_payments_cents += t.amount_cents
            est.n_early_payments += 1
        else:
            est.other_credits_cents += t.amount_cents
            est.n_other_credits += 1
    est.item_ids = [t.id for t in members if settlement is None or t.id != settlement.id]
    est.estimated_cents = est.purchases_cents - est.early_payments_cents - est.other_credits_cents
    return est
