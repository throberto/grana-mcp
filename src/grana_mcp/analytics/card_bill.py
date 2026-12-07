"""Open credit card bill (pure functions, no I/O).

Pluggy's ``GET /bills`` only returns closed bills. When the bank marks the
transactions that are on a closed bill (``bill_id``, Open Finance ``billId``),
the open bill holds the transactions without ``bill_id`` from the last closing
up to the day before the next one (last closing + one month), future-dated
installments included; the previous bill's payment is left out as below. Banks
that only send an installment once it is billed leave the open bill without them,
so the next installment of each purchase on the previous bill is expected.

Otherwise the open bill is estimated by date:

* purchases: debits (``amount_cents < 0``) with
  ``last_closing <= posted_date <= today``. Inclusive on the closing day:
  installments dated on the closing day belong to the new bill;
* credits: credits (``amount_cents > 0``) with ``last_closing < posted_date <= today``,
  EXCEPT the one that settled the previous bill (amount equal to the previous
  bill's total, ±1 cent). The rest are early payments ("antecipações") or
  refunds/other credits;
* estimate = purchases - early payments - other credits;
* scheduled: debits dated after ``today`` (future installments), per month.

``bill_month`` (Open Finance ``billForecastDate``) is stored but not used: at
least one issuer sends two different months within a single closed bill.
"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

SETTLEMENT_TOLERANCE_CENTS = 1
PAYMENT_OPERATION = "PAGAMENTO_FATURA"
PAYMENT_CATEGORY = "credit card payment"

CAVEAT_ESTIMATE = "Estimativa: o valor oficial só existe quando a fatura fecha."
CAVEAT_BANK = (
    "Compras que o banco ainda não pôs em nenhuma fatura fechada, do último fechamento até "
    "a véspera do próximo (estimado em um mês); ainda pode mudar até o fechamento."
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
    installment_number: int | None = None
    installment_total: int | None = None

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


@dataclass(frozen=True, slots=True)
class ExpectedInstallment:
    """Next installment of a purchase on the previous bill, not sent by the bank yet."""

    source_id: str
    number: int
    total: int
    amount_cents: int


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
    by_bank: bool = False  # the bank marks closed-bill transactions (bill_id)
    next_closing_date: date | None = None
    unbilled_before_closing: int = 0
    expected_installments: list[ExpectedInstallment] = field(default_factory=list)
    item_ids: list[str] = field(default_factory=list)
    scheduled_by_month: dict[str, tuple[int, int]] = field(default_factory=dict)
    caveats: list[str] = field(default_factory=list)


def last_closed_bill(bills: Iterable[ClosedBill], today: date) -> ClosedBill | None:
    """Most recent bill with a closing date on or before ``today``."""
    closed = [b for b in bills if b.closing_date is not None and b.closing_date <= today]
    return max(closed, key=lambda b: (b.closing_date or date.min, b.due_date), default=None)


def scheduled_by_month(txs: Iterable[CardTx], after: date) -> dict[str, tuple[int, int]]:
    """Debits dated after ``after`` and not on a closed bill: ``{"YYYY-MM": (cents, count)}``."""
    out: dict[str, tuple[int, int]] = {}
    for t in txs:
        if t.posted_date > after and t.amount_cents < 0 and not t.bill_id:
            key = t.posted_date.strftime("%Y-%m")
            cents, n = out.get(key, (0, 0))
            out[key] = (cents - t.amount_cents, n + 1)
    return dict(sorted(out.items()))


def add_month(d: date) -> date:
    year, month = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return d.replace(year=year, month=month, day=min(d.day, monthrange(year, month)[1]))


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
    next_closing = est.next_closing_date = add_month(closing)
    est.by_bank = any(t.bill_id for t in txs)

    def in_open_bill(t: CardTx) -> bool:
        if est.by_bank:
            start_ok = closing <= t.posted_date if t.amount_cents < 0 else closing < t.posted_date
            return not t.bill_id and start_ok and t.posted_date < next_closing
        if t.amount_cents < 0:
            return closing <= t.posted_date <= today
        return closing < t.posted_date <= today

    if est.by_bank:
        est.scheduled_by_month = scheduled_by_month(txs, next_closing - timedelta(days=1))
        est.unbilled_before_closing = sum(
            1
            for t in txs
            if not t.bill_id and t.amount_cents < 0
            and closing - timedelta(days=31) < t.posted_date < closing
        )  # fmt: skip
        est.caveats.insert(0, CAVEAT_BANK)
        if est.unbilled_before_closing:
            est.caveats.insert(
                0,
                f"{est.unbilled_before_closing} compra(s) anteriores ao fechamento ainda não "
                "aparecem em nenhuma fatura fechada (pode ser cópia pendente de uma compra já "
                "lançada) e ficaram fora da conta.",
            )
    else:
        est.scheduled_by_month = scheduled_by_month(txs, today)
        est.caveats.insert(0, CAVEAT_ESTIMATE)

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
    elif previous.total_cents > 0 and today <= previous.due_date:
        est.caveats.insert(
            0,
            f"A fatura anterior vence em {previous.due_date.strftime('%d/%m')} e ainda não "
            "aparece paga; ela não entra na fatura aberta.",
        )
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
    if est.by_bank:
        older = [b.closing_date for b in bills if b.closing_date and b.closing_date < closing]
        cycle_start = max(older, default=closing - timedelta(days=31))
        _expect_installments(est, txs, previous.id, cycle_start, next_closing)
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
    expected = sum(-e.amount_cents for e in est.expected_installments)
    est.estimated_cents = (
        est.purchases_cents + expected - est.early_payments_cents - est.other_credits_cents
    )
    return est


def _expect_installments(
    est: OpenBillEstimate,
    txs: list[CardTx],
    previous_id: str,
    cycle_start: date,
    next_closing: date,
) -> None:
    """Installments the bank only sends once billed: the next one of each purchase on the
    previous bill joins the open bill, the rest are scheduled one per month."""
    sent = {
        (t.amount_cents, t.installment_number, t.installment_total)
        for t in txs
        if not t.bill_id and t.installment_number
    }
    for t in sorted(txs, key=lambda t: (t.posted_date, t.id)):
        n, total = t.installment_number, t.installment_total
        if (
            t.bill_id != previous_id
            or not n
            or not total
            or n >= total
            or t.amount_cents >= 0
            or t.posted_date <= cycle_start
            or (t.amount_cents, n + 1, total) in sent
        ):
            continue
        est.expected_installments.append(ExpectedInstallment(t.id, n + 1, total, t.amount_cents))
        month = next_closing
        for _ in range(n + 2, total + 1):
            month = add_month(month)
            key = month.strftime("%Y-%m")
            cents, count = est.scheduled_by_month.get(key, (0, 0))
            est.scheduled_by_month[key] = (cents - t.amount_cents, count + 1)
    est.scheduled_by_month = dict(sorted(est.scheduled_by_month.items()))
    if est.expected_installments:
        est.caveats.insert(
            0,
            f"{len(est.expected_installments)} parcela(s) prevista(s) a partir da fatura "
            "anterior: o banco só manda a parcela quando ela é lançada.",
        )
