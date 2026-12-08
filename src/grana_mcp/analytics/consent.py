"""What each institution shares under the consent (Open Finance Resources API)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

PRODUCT_LABELS = {
    "ACCOUNT": "Conta",
    "CREDIT_CARD_ACCOUNT": "Cartão de crédito",
    "LOAN": "Empréstimo",
    "FINANCING": "Financiamento",
    "UNARRANGED_ACCOUNT_OVERDRAFT": "Cheque especial",
    "INVOICE_FINANCING": "Direitos creditórios descontados",
    "BANK_FIXED_INCOME": "Renda fixa bancária",
    "CREDIT_FIXED_INCOME": "Renda fixa de crédito",
    "VARIABLE_INCOME": "Renda variável",
    "TREASURE_TITLE": "Tesouro Direto",
    "FUND": "Fundo de investimento",
    "EXCHANGE": "Câmbio",
}

STATUS_LABELS = {
    "AVAILABLE": "disponível",
    "UNAVAILABLE": "indisponível",
    "TEMPORARILY_UNAVAILABLE": "temporariamente indisponível",
    "PENDING_AUTHORISATION": "aguardando autorização",
}

STATUS_PLURALS = {
    "AVAILABLE": "disponíveis",
    "UNAVAILABLE": "indisponíveis",
    "TEMPORARILY_UNAVAILABLE": "temporariamente indisponíveis",
}

STATUS_ORDER = list(STATUS_LABELS)

READ_BY_GRANA = {
    "ACCOUNT",
    "CREDIT_CARD_ACCOUNT",
    "LOAN",
    "FINANCING",
    "UNARRANGED_ACCOUNT_OVERDRAFT",
    "INVOICE_FINANCING",
    "BANK_FIXED_INCOME",
    "CREDIT_FIXED_INCOME",
    "VARIABLE_INCOME",
    "TREASURE_TITLE",
    "FUND",
}

NEEDS_ACTION = {
    "TEMPORARILY_UNAVAILABLE": "a instituição bloqueou temporariamente (ex.: suspeita de fraude); "
    "veja no app do banco",
    "PENDING_AUTHORISATION": "falta autorizar no banco (ex.: conta com mais de um titular)",
}


@dataclass(frozen=True, slots=True)
class ResourceCount:
    type: str
    status: str
    count: int

    @property
    def product(self) -> str:
        return PRODUCT_LABELS.get(self.type, self.type)

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)


def by_item(conn: sqlite3.Connection) -> dict[str, list[ResourceCount]]:
    out: dict[str, list[ResourceCount]] = {}
    for r in conn.execute("SELECT item_id, type, status, n FROM item_resources"):
        out.setdefault(r["item_id"], []).append(ResourceCount(r["type"], r["status"], r["n"]))
    order = list(PRODUCT_LABELS)
    for rows in out.values():
        rows.sort(
            key=lambda c: (
                order.index(c.type) if c.type in order else len(order),
                c.type,
                STATUS_ORDER.index(c.status) if c.status in STATUS_ORDER else len(STATUS_ORDER),
            )
        )
    return out


def empty_note(collected_at: str | None) -> str:
    if collected_at:
        return "a instituição não declarou nenhum produto no consentimento"
    return "lista ainda não obtida (conexão sem Open Finance ou ainda não coletada)"


def _count_text(c: ResourceCount) -> str:
    label = STATUS_PLURALS.get(c.status, c.status_label) if c.count > 1 else c.status_label
    return f"{c.count} {label}"


def describe(rows: list[ResourceCount]) -> str:
    """One line per item: 'Conta (1), Tesouro Direto (7 disponíveis, 11 indisponíveis)'."""
    parts = []
    for product in dict.fromkeys(c.product for c in rows):
        mine = [c for c in rows if c.product == product]
        if all(c.status == "AVAILABLE" for c in mine):
            text = f"{product} ({sum(c.count for c in mine)})"
        else:
            text = f"{product} (" + ", ".join(_count_text(c) for c in mine) + ")"
        if not any(c.type in READ_BY_GRANA for c in mine):
            text += " [o grana não lê]"
        parts.append(text)
    return ", ".join(parts)
