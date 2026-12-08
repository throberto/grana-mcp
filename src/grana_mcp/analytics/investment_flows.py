"""Investment movements: contributions, withdrawals, taxes and returns computed from the flow."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from grana_mcp.money import format_brl
from grana_mcp.privacy.redact import sanitize_text

WITHDRAWAL_TYPES = {"SELL", "AMORTIZATION"}
TYPE_LABELS = {
    "BUY": "aplicação",
    "SELL": "resgate",
    "INTEREST": "juros",
    "AMORTIZATION": "amortização",
    "TAX": "imposto",
    "TRANSFER": "transferência",
}


def money(cents: int) -> dict[str, Any]:
    return {"cents": cents, "brl": format_brl(cents)}


def kind(r: sqlite3.Row) -> str:
    if r["type"] == "BUY" and r["direction"] == "out":
        return "retenção de imposto"
    return TYPE_LABELS.get(r["type"], str(r["type"]).lower())


def net_cents(r: sqlite3.Row) -> int:
    if r["net_cents"] is not None:
        return int(r["net_cents"])
    return int(r["amount_cents"] - r["income_tax_cents"] - r["iof_cents"])


def rows(
    conn: sqlite3.Connection, start: date, end: date, investment: str | None = None
) -> list[sqlite3.Row]:
    pattern = f"%{investment}%" if investment else None
    return conn.execute(
        "SELECT * FROM investment_transactions WHERE date BETWEEN ? AND ? "
        "AND (? IS NULL OR investment_name LIKE ?) ORDER BY date DESC, id",
        (start.isoformat(), end.isoformat(), pattern, pattern),
    ).fetchall()


def totals(txs: list[sqlite3.Row]) -> dict[str, Any]:
    contributed = sum(r["amount_cents"] for r in txs if r["direction"] == "in")
    withdrawals = [r for r in txs if r["direction"] == "out" and r["type"] in WITHDRAWAL_TYPES]
    interest = [r for r in txs if r["type"] == "INTEREST"]
    return {
        "contributed": money(contributed),
        "withdrawn_gross": money(sum(r["amount_cents"] for r in withdrawals)),
        "withdrawn_net": money(sum(net_cents(r) for r in withdrawals)),
        "interest_paid": money(sum(r["amount_cents"] for r in interest)),
        "income_tax": money(sum(r["income_tax_cents"] for r in txs)),
        "iof": money(sum(r["iof_cents"] for r in txs)),
        "fees": money(sum(r["fees_cents"] for r in txs)),
        "movements": len(txs),
    }


def by_month(txs: list[sqlite3.Row]) -> list[dict[str, Any]]:
    months: dict[str, list[int]] = {}
    for r in txs:
        m = months.setdefault(r["date"][:7], [0, 0, 0])
        if r["direction"] == "in":
            m[0] += r["amount_cents"]
        elif r["type"] in WITHDRAWAL_TYPES:
            m[1] += r["amount_cents"]
        m[2] += r["income_tax_cents"]
    return [
        {
            "month": k,
            "contributed": money(v[0]),
            "withdrawn_gross": money(v[1]),
            "income_tax": money(v[2]),
        }
        for k, v in sorted(months.items())
    ]


def returns(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    """Return of each fixed income position whose whole history is stored.

    The history is complete when the first contribution is on or before the
    purchase date. Active positions are valued at their last gross and net
    balances; withdrawn ones need at least one withdrawal. Funds are skipped:
    their movements mix quota withholdings and zero-valued entries.
    """
    positions: dict[str, list[sqlite3.Row]] = {}
    for r in conn.execute(
        "SELECT * FROM investment_transactions WHERE investment_type = 'FIXED_INCOME' "
        "ORDER BY date, id"
    ):
        positions.setdefault(r["investment_id"], []).append(r)
    current = {
        r["id"]: r
        for r in conn.execute("SELECT id, gross_cents, net_cents, as_of FROM investments")
    }
    out = []
    for inv_id, txs in positions.items():
        first = txs[0]
        ins = [r for r in txs if r["direction"] == "in"]
        outs = [r for r in txs if r["direction"] == "out"]
        purchase = first["purchase_date"]
        if not ins or not purchase or ins[0]["date"] > purchase:
            continue
        pos = current.get(inv_id)
        if pos is None and not outs:
            continue
        gross_now = int(pos["gross_cents"] or 0) if pos else 0
        net_now = int(pos["net_cents"] if pos and pos["net_cents"] is not None else gross_now)
        invested = sum(r["amount_cents"] for r in ins)
        gross_gain = gross_now + sum(r["amount_cents"] for r in outs) - invested
        net_gain = net_now + sum(net_cents(r) for r in outs) - invested
        end = (pos["as_of"] or today.isoformat()) if pos else outs[-1]["date"]
        out.append(
            {
                "name": sanitize_text(first["investment_name"], 60),
                "status": "ativo" if pos else "resgatado",
                "first_contribution": ins[0]["date"],
                "until": end,
                "days": (date.fromisoformat(end) - date.fromisoformat(ins[0]["date"])).days,
                "invested": money(invested),
                "gross_gain": money(gross_gain),
                "net_gain": money(net_gain),
                "gross_return_pct": round(gross_gain * 100 / invested, 2) if invested else None,
                "net_return_pct": round(net_gain * 100 / invested, 2) if invested else None,
                "contributions": len(ins),
            }
        )
    return sorted(out, key=lambda p: p["invested"]["cents"], reverse=True)


def listing(txs: list[sqlite3.Row], limit: int) -> list[dict[str, Any]]:
    return [
        {
            "date": r["date"],
            "investment": sanitize_text(r["investment_name"], 60),
            "kind": kind(r),
            "direction": "entrada" if r["direction"] == "in" else "saída",
            "amount": money(r["amount_cents"]),
            "net": money(net_cents(r)),
            "income_tax": money(r["income_tax_cents"]),
            "iof": money(r["iof_cents"]),
        }
        for r in txs[:limit]
    ]


def summary(t: dict[str, Any], label: str) -> str:
    if not t["movements"]:
        return (
            f"Nenhuma movimentação de investimento em {label}. A Open Finance só manda os "
            "últimos 12 meses; o histórico mais antigo se acumula a cada sync."
        )
    return (
        f"{label}: {t['contributed']['brl']} aplicados, {t['withdrawn_gross']['brl']} "
        f"resgatados ({t['withdrawn_net']['brl']} líquidos), {t['income_tax']['brl']} de IR "
        f"e {t['iof']['brl']} de IOF em {t['movements']} movimentações."
    )
