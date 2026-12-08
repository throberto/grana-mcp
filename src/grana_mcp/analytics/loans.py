"""Credit contracts (loans, financings, overdraft) as of the last sync."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from statistics import median
from typing import Any

from grana_mcp.money import format_brl
from grana_mcp.privacy.redact import sanitize_text

KIND_LABELS = {
    "LOAN": "Empréstimo",
    "FINANCING": "Financiamento",
    "UNARRANGED_ACCOUNT_OVERDRAFT": "Adiantamento a depositante",
    "INVOICE_FINANCING": "Direitos creditórios descontados",
}

TYPE_LABELS = {
    "HOME_EQUITY": "Home equity",
    "CHEQUE_ESPECIAL": "Cheque especial",
    "CONTA_GARANTIDA": "Conta garantida",
    "CAPITAL_GIRO_TETO_ROTATIVO": "Capital de giro rotativo",
    "CREDITO_PESSOAL_SEM_CONSIGNACAO": "Crédito pessoal",
    "CREDITO_PESSOAL_COM_CONSIGNACAO": "Crédito consignado",
    "MICROCREDITO_PRODUTIVO_ORIENTADO": "Microcrédito",
    "CAPITAL_GIRO_PRAZO_VENCIMENTO_ATE_365_DIAS": "Capital de giro (até 1 ano)",
    "CAPITAL_GIRO_PRAZO_VENCIMENTO_SUPERIOR_365_DIAS": "Capital de giro (mais de 1 ano)",
    "AQUISICAO_BENS_VEICULOS_AUTOMOTORES": "Financiamento de veículo",
    "AQUISICAO_BENS_OUTROS_BENS": "Financiamento de bens",
    "MICROCREDITO": "Microcrédito",
    "CUSTEIO": "Custeio",
    "INVESTIMENTO": "Investimento",
    "INDUSTRIALIZACAO": "Industrialização",
    "COMERCIALIZACAO": "Comercialização",
    "FINANCIAMENTO_HABITACIONAL_SFH": "Financiamento habitacional (SFH)",
    "FINANCIAMENTO_HABITACIONAL_EXCETO_SFH": "Financiamento habitacional (fora do SFH)",
    "ADIANTAMENTO_A_DEPOSITANTES": "Adiantamento a depositante",
}

AMORTIZATION_LABELS = {
    "SAC": "SAC (parcelas decrescentes)",
    "PRICE": "Price (parcelas fixas)",
    "SAM": "SAM (misto de SAC e Price)",
    "WITHOUT_AMORTIZATION_SYSTEM": "sem sistema de amortização",
    "OTHERS": "outro",
}

UNIT_LABELS = {"DAY": "dia(s)", "WEEK": "semana(s)", "MONTH": "mês(es)", "YEAR": "ano(s)"}

INDEXER_LABELS = {
    "TR_TBF": "TR",
    "TJLP": "TJLP",
    "TLP": "TLP",
    "CDI": "CDI",
    "SELIC": "Selic",
    "IGPM": "IGP-M",
    "IPCA": "IPCA",
    "IPCC": "IPCC",
}

NO_INDEXER = {None, "", "PRE_FIXADO", "SEM_SUB_TIPO_INDEXADOR"}
PERIODICITY_SUFFIX = {"MONTHLY": "a.m.", "YEARLY": "a.a."}

REVOLVING_TYPES = {"CHEQUE_ESPECIAL", "CONTA_GARANTIDA", "CAPITAL_GIRO_TETO_ROTATIVO"}
RECENT_PAYMENTS = 3
YEAR_DAYS = 365


def money(cents: int) -> dict[str, Any]:
    return {"cents": cents, "brl": format_brl(cents)}


def opt_money(cents: int | None) -> dict[str, Any] | None:
    return money(cents) if cents is not None else None


def percent(fraction: float) -> str:
    return f"{fraction * 100:.2f}".replace(".", ",") + "%"


def rate_text(rate: dict[str, Any]) -> str | None:
    """'TR + 9,50% a.a. (nominal)' or '7,90% a.m. (efetiva)'."""
    pre, post = rate.get("pre_fixed") or 0.0, rate.get("post_fixed") or 0.0
    subtype = rate.get("indexer_subtype")
    if rate.get("indexer") == "PRE_FIXADO" or subtype in NO_INDEXER:
        text = percent(pre or post) if pre or post else None
    else:
        index = INDEXER_LABELS.get(str(subtype), str(subtype))
        spread = post or pre
        text = f"{index} + {percent(spread)}" if spread else index
    if text is None:
        return None
    suffix = PERIODICITY_SUFFIX.get(rate.get("periodicity") or "")
    if suffix:
        text += f" {suffix}"
    kind = {"EFFECTIVE": "efetiva", "NOMINAL": "nominal"}.get(rate.get("tax_type") or "")
    return f"{text} ({kind})" if kind else text


def _is_revolving(r: sqlite3.Row) -> bool:
    return r["type"] in REVOLVING_TYPES or r["kind"] == "UNARRANGED_ACCOUNT_OVERDRAFT"


def _institutions(conn: sqlite3.Connection) -> dict[str, str]:
    out: dict[str, str] = {}
    for r in conn.execute(
        "SELECT item_id, GROUP_CONCAT(DISTINCT institution) AS names FROM accounts "
        "WHERE institution IS NOT NULL GROUP BY item_id"
    ):
        names = (r["names"] or "").split(",")
        if len(names) == 1 and names[0]:
            out[r["item_id"]] = names[0]
    return out


def _payments(conn: sqlite3.Connection) -> dict[str, list[sqlite3.Row]]:
    out: dict[str, list[sqlite3.Row]] = {}
    for r in conn.execute(
        "SELECT loan_id, paid_date, amount_cents, over_parcel FROM loan_payments "
        "ORDER BY loan_id, paid_date"
    ):
        out.setdefault(r["loan_id"], []).append(r)
    return out


def contracts(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    """One dict per contract, largest outstanding balance first."""
    institutions = _institutions(conn)
    payments = _payments(conn)
    year_ago = (today - timedelta(days=YEAR_DAYS)).isoformat()
    rows = conn.execute(
        "SELECT l.*, COALESCE(p.display_name, l.profile_id) AS profile FROM loans l "
        "LEFT JOIN profiles p ON p.id = l.profile_id "
        "ORDER BY COALESCE(l.outstanding_cents, 0) DESC, l.id"
    ).fetchall()
    out = []
    for r in rows:
        paid = payments.get(r["id"], [])
        regular = [p for p in paid if not p["over_parcel"]]
        recent = [p["amount_cents"] for p in regular[-RECENT_PAYMENTS:]]
        rates = [t for t in (rate_text(x) for x in json.loads(r["interest_rates"])) if t]
        item: dict[str, Any] = {
            "id": r["id"],
            "kind": KIND_LABELS.get(r["kind"], r["kind"]),
            "type": TYPE_LABELS.get(r["type"] or "", r["type"]),
            "product": sanitize_text(r["product_name"], 60),
            "institution": institutions.get(r["item_id"]),
            "profile": sanitize_text(r["profile"], 40),
            "outstanding": opt_money(r["outstanding_cents"]),
            "contract_amount": opt_money(r["contract_cents"]),
            "cet_annual": percent(r["cet"]) if r["cet"] is not None else None,
            "interest_rates": rates,
            "amortization": AMORTIZATION_LABELS.get(r["amortization"] or "", r["amortization"]),
            "contract_date": r["contract_date"],
            "final_due_date": r["due_date"],
            "has_insurance": None if r["has_insurance"] is None else bool(r["has_insurance"]),
            "warranties": json.loads(r["warranties"]),
            "as_of": r["as_of"],
        }
        if not _is_revolving(r):
            item["installments"] = {
                "total": r["installments_total"],
                "paid": r["installments_paid"],
                "remaining": r["remaining"]
                if r["remaining"] is not None
                else r["installments_due"],
                "past_due": r["installments_past_due"],
                "unit": UNIT_LABELS.get(r["remaining_unit"] or "", r["remaining_unit"]),
            }
            item["first_installment_due_date"] = r["first_installment_due_date"]
        if paid:
            item["last_payment"] = {
                "date": paid[-1]["paid_date"],
                "amount": money(paid[-1]["amount_cents"]),
            }
            item["recent_installment"] = money(int(median(recent))) if recent else None
            item["paid_last_12_months"] = money(
                sum(p["amount_cents"] for p in paid if p["paid_date"] >= year_ago)
            )
            item["extra_payments"] = sum(1 for p in paid if p["over_parcel"])
        out.append(item)
    return out


def summary(items: list[dict[str, Any]]) -> str:
    if not items:
        return (
            "Nenhum empréstimo ou financiamento nas conexões. Só aparecem contratos de "
            "instituições conectadas que liberam o produto no consentimento (veja status)."
        )
    owed = sum(i["outstanding"]["cents"] for i in items if i["outstanding"])
    parts = []
    for i in items:
        if not i["outstanding"] or not i["outstanding"]["cents"]:
            continue
        text = f"{i['type'] or i['kind']}: {i['outstanding']['brl']}"
        inst = i.get("installments")
        if inst and inst["remaining"] is not None and inst["unit"]:
            text += f", faltam {inst['remaining']} {inst['unit']}"
        if i["cet_annual"]:
            text += f", CET de {i['cet_annual']} ao ano"
        parts.append(text)
    head = f"{len(items)} contrato(s), saldo devedor total {format_brl(owed)}"
    return head + (": " + "; ".join(parts) + "." if parts else ".")
