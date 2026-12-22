"""Weekly digest: what is due soon, last week's spending and what looks off.

Gathers data already computed elsewhere (bills, investment deadlines, recurring
charges, budgets) and renders it as Markdown. Read-only; no network.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from grana_mcp import board
from grana_mcp.analytics import queries
from grana_mcp.analytics.periods import Period, month_bounds, shift_month
from grana_mcp.money import format_brl
from grana_mcp.pipeline import recurring
from grana_mcp.privacy.redact import sanitize_text
from grana_mcp.providers.pluggy import SAO_PAULO

DEFAULT_DAYS = 14
MIN_DAYS = 7
MAX_DAYS = 31
WEEK_DAYS = 7
BASELINE_WEEKS = 8
BASELINE_MONTHS = 3
CATEGORY_RATIO = 1.5
CATEGORY_MIN_EXCESS = 150_00
BUDGET_WARN_PCT = 80
CONSENT_WARN_DAYS = 30
STALE_SYNC_DAYS = 2
OK_ITEM_STATUSES = {"UPDATED", "UPDATING"}
MAX_LIST = 10


def _ddmm(d: date | str) -> str:
    return (date.fromisoformat(d) if isinstance(d, str) else d).strftime("%d/%m")


def _in_days(n: int) -> str:
    return "hoje" if n == 0 else "amanhã" if n == 1 else f"em {n} dias"


def _local(iso: str) -> datetime:
    when = datetime.fromisoformat(iso)
    return when.astimezone(SAO_PAULO) if when.tzinfo else when


def past_week(today: date) -> Period:
    return Period(today - timedelta(days=WEEK_DAYS - 1), today, "semana")


def week_spending(conn: sqlite3.Connection, today: date) -> dict[str, Any]:
    week = past_week(today)
    total = queries.spending_total(conn, week, today)
    before = Period(
        week.start - timedelta(weeks=BASELINE_WEEKS), week.start - timedelta(days=1), "base"
    )
    baseline = queries.spending_total(conn, before, today).cents // BASELINE_WEEKS
    cats = queries.spending_by(conn, week, today, "category")
    return {
        "from": week.start.isoformat(),
        "to": week.end.isoformat(),
        "total_cents": total.cents,
        "count": total.count,
        "weekly_average_cents": baseline,
        "top_categories": [(b.key, b.cents) for b in cats[:5]],
    }


def _same_days(y: int, m: int, day: int) -> Period:
    start, end = month_bounds(y, m)
    return Period(start, start.replace(day=min(day, end.day)), f"{y:04d}-{m:02d}")


def category_alerts(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    """Categories whose month-to-date spending is well above the same days of past months."""
    month = board.month_period(today)
    now = {b.key: b.cents for b in queries.spending_by(conn, month, today, "category")}
    past: dict[str, int] = {}
    for k in range(1, BASELINE_MONTHS + 1):
        y, m = shift_month(today.year, today.month, -k)
        for b in queries.spending_by(conn, _same_days(y, m, today.day), today, "category"):
            past[b.key] = past.get(b.key, 0) + b.cents
    out = []
    for key, cents in now.items():
        avg = past.get(key, 0) // BASELINE_MONTHS
        if cents - avg >= CATEGORY_MIN_EXCESS and cents >= avg * CATEGORY_RATIO:
            out.append({"category": key, "month_to_date_cents": cents, "average_cents": avg})
    return sorted(out, key=lambda a: -(a["month_to_date_cents"] - a["average_cents"]))


def recurring_alerts(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    """Recurring charges billed last week at a new price, or detected for the first time."""
    since = past_week(today).start
    out = []
    for s in recurring.detect(recurring.load_charges(conn, today), today):
        if not s.active or s.last_date < since:
            continue
        if s.occurrences == recurring.MIN_OCCURRENCES:
            kind = "nova"
        elif s.price_changed:
            kind = "preço mudou"
        else:
            continue
        out.append(
            {
                "kind": kind,
                "merchant": (sanitize_text(s.label) or s.key)[:40],
                "cents": s.last_cents,
                "previous_cents": s.previous_cents,
                "date": s.last_date.isoformat(),
            }
        )
    return out


def budget_alerts(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    return [
        {
            "category": sanitize_text(b.category),
            "person": sanitize_text(b.person) if b.person else None,
            "spent_cents": b.spent_cents,
            "limit_cents": b.limit_cents,
            "pct": b.pct,
        }
        for b in board.budgets(conn, today)
        if b.pct >= BUDGET_WARN_PCT
    ]


def sync_health(conn: sqlite3.Connection, today: date) -> dict[str, Any]:
    last = conn.execute("SELECT MAX(finished_at) FROM sync_runs WHERE status = 'ok'").fetchone()[0]
    warnings = []
    if last is None:
        warnings.append("Nenhuma sincronização concluída. Rode 'grana-mcp sync'.")
    elif (today - _local(last).date()).days >= STALE_SYNC_DAYS:
        warnings.append(
            f"Último sync com sucesso em {_ddmm(_local(last).date())}: confira o agendamento."
        )
    for r in conn.execute(
        "SELECT id, connector_name, status, consent_expires_at FROM items ORDER BY id"
    ):
        name = sanitize_text(r["connector_name"], 40) or r["id"]
        if r["status"] and r["status"] not in OK_ITEM_STATUSES:
            warnings.append(f"Conexão {name} com status {r['status']}: confira no Meu Pluggy.")
        if r["consent_expires_at"]:
            left = (date.fromisoformat(r["consent_expires_at"][:10]) - today).days
            if left < 0:
                warnings.append(f"Autorização de {name} EXPIROU: renove no Meu Pluggy.")
            elif left <= CONSENT_WARN_DAYS:
                warnings.append(
                    f"Autorização de {name} expira {_in_days(left)}: renove no Meu Pluggy."
                )
    return {"last_sync": last, "warnings": warnings}


def _bill_lines(d: dict[str, Any]) -> list[str]:
    lines = []
    for b in d["bills_due"]:
        left = b["remaining"]["cents"]
        status = f"falta pagar {format_brl(left)}" if left > 0 else "paga"
        lines.append(
            f"- {_ddmm(b['due_date'])} ({_in_days(b['days_left'])}): {b['account']}, fatura de "
            f"{b['total']['brl']}, {status}."
        )
    for c in d["open_bills"]:
        approx = "" if c["exact"] else "~"
        closing = f", fecha por volta de {_ddmm(c['closing'])}" if c["closing"] else ""
        value = f"{approx}{c['estimated']['brl']}"
        lines.append(f"- Fatura aberta de {c['account']}: {value}{closing}.")
    return lines


def _card_use_line(a: dict[str, Any]) -> str:
    if a["just_closed"]:
        bill = f"na fatura que fechou em {_ddmm(a['just_closed'])}"
    else:
        closing = f" (fecha por volta de {_ddmm(a['closing'])})" if a["closing"] else ""
        bill = f"na fatura aberta{closing}"
    expected = (
        f"acima do gasto esperado de {a['expected']['brl']}"
        if a["expected"]
        else f"bem acima do costume, de {a['usual']['brl']} por fatura"
    )
    return f"- Cartões de {a['person']}: {a['spent']['brl']} {bill}, {expected}."


def _anomaly_lines(d: dict[str, Any]) -> list[str]:
    lines = [
        f"- Saldo de {c['person']} deve ficar negativo em {_ddmm(c['first_negative'])}, "
        f"chegando a {c['lowest']['brl']} em {_ddmm(c['lowest']['date'])} (contando "
        "faturas, recorrentes e receitas esperadas; veja a projeção de caixa)."
        for c in d.get("cash_alerts", [])
    ]
    lines += [
        f"- {a['person']} deve {a['balance']['brl']} dos cartões; a fatura de "
        f"{_ddmm(a['overdue_since'])} venceu e não aparece devolvida (veja o acerto dos cartões)."
        for a in d.get("settlement_alerts", [])
    ]
    lines += [_card_use_line(a) for a in d.get("card_use_alerts", [])]
    lines += [
        f"- {a['category']}: {format_brl(a['month_to_date_cents'])} no mês até "
        f"{_ddmm(d['as_of'])}; média de {format_brl(a['average_cents'])} até o mesmo dia "
        f"nos {BASELINE_MONTHS} meses anteriores."
        for a in d["category_alerts"][:MAX_LIST]
    ]
    for r in d["recurring_alerts"][:MAX_LIST]:
        if r["kind"] == "nova":
            lines.append(
                f"- Nova cobrança recorrente: {r['merchant']}, {format_brl(r['cents'])} por mês."
            )
        else:
            lines.append(
                f"- {r['merchant']} mudou de preço: {format_brl(r['cents'])} "
                f"(antes {format_brl(r['previous_cents'] or 0)})."
            )
    for b in d["budget_alerts"]:
        who = f" ({b['person']})" if b["person"] else ""
        lines.append(
            f"- Orçamento de {b['category']}{who}: {format_brl(b['spent_cents'])} de "
            f"{format_brl(b['limit_cents'])} ({round(b['pct'])}%)."
        )
    return lines


def render(d: dict[str, Any]) -> str:
    """Markdown for the CLI, a file or a local notification."""
    today = date.fromisoformat(d["as_of"])
    until = date.fromisoformat(d["until"])
    w = d["week"]
    out = [
        f"# Resumo semanal · {today.strftime('%d/%m/%Y')}",
        "",
        f"Próximos {d['days']} dias (até {_ddmm(until)}) e a semana de {_ddmm(w['from'])} a "
        f"{_ddmm(w['to'])}.",
        "",
        "## Faturas de cartão",
        *(_bill_lines(d) or ["- Nenhuma fatura a vencer no período."]),
        "",
        "## Investimentos",
        *(
            [
                f"- {_ddmm(e['date'])} ({_in_days(e['days_left'])}): {e['name']}, {e['kind']}, "
                f"{e['value']['brl']}."
                for e in d["investment_deadlines"][:MAX_LIST]
            ]
            or ["- Nada vence nem sai da carência no período."]
        ),
        "",
        "## Semana que passou",
        f"- Gasto: {format_brl(w['total_cents'])} em {w['count']} lançamento(s); média semanal "
        f"das {BASELINE_WEEKS} semanas anteriores: {format_brl(w['weekly_average_cents'])}.",
    ]
    if w["top_categories"]:
        out.append(
            "- Maiores categorias: "
            + "; ".join(f"{k} {format_brl(c)}" for k, c in w["top_categories"])
            + "."
        )
    out += ["", "## Fora do padrão", *(_anomaly_lines(d) or ["- Nada fora do padrão."])]
    sync = d["sync"]
    last = sync["last_sync"]
    out += [
        "",
        "## Sincronização",
        f"- Último sync: {_local(last).strftime('%d/%m %H:%M') if last else 'nunca'}.",
        *(f"- {msg}" for msg in sync["warnings"]),
    ]
    return "\n".join(out) + "\n"


def summary(d: dict[str, Any]) -> str:
    unpaid = [b for b in d["bills_due"] if b["remaining"]["cents"] > 0]
    parts = []
    if unpaid:
        parts.append(
            f"{len(unpaid)} fatura(s) a vencer "
            f"({format_brl(sum(b['remaining']['cents'] for b in unpaid))})"
        )
    if d["investment_deadlines"]:
        parts.append(f"{len(d['investment_deadlines'])} vencimento(s) ou fim de carência")
    n_alerts = (
        len(d["category_alerts"])
        + len(d["recurring_alerts"])
        + len(d["budget_alerts"])
        + len(d.get("cash_alerts", []))
        + len(d.get("settlement_alerts", []))
        + len(d.get("card_use_alerts", []))
    )
    if n_alerts:
        parts.append(f"{n_alerts} alerta(s) fora do padrão")
    if d["sync"]["warnings"]:
        parts.append(f"{len(d['sync']['warnings'])} aviso(s) de sincronização")
    spent = format_brl(d["week"]["total_cents"])
    head = f"Resumo de {_ddmm(d['as_of'])}: gasto de {spent} na semana"
    return head + ("; " + "; ".join(parts) if parts else "; nada a vencer nem fora do padrão") + "."
