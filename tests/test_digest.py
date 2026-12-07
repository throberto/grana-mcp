"""Weekly digest over a synthetic SQLite."""

from __future__ import annotations

import itertools
import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from grana_mcp import board, cli, config
from grana_mcp.server import GranaTools
from grana_mcp.store import db

TODAY = date(2026, 11, 15)
_ids = itertools.count(1)


def add_tx(
    conn: sqlite3.Connection,
    posted: str,
    cents: int,
    desc: str,
    category: str,
    account: str = "chk",
) -> None:
    conn.execute(
        "INSERT INTO transactions (id, account_id, profile_id, posted_date, amount_cents, "
        "description_raw, category, status, source, synced_at) "
        "VALUES (?, ?, 'casa', ?, ?, ?, ?, 'POSTED', 'pluggy', 'x')",
        (f"t{next(_ids)}", account, posted, cents, desc, category),
    )


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(config.db_path())
    c.executescript(
        "INSERT INTO profiles VALUES ('casa', 'Casa', 'x');"
        "INSERT INTO items (id, profile_id, connector_name, status, consent_expires_at) VALUES "
        "('i1', 'casa', 'Banco Sintetico', 'UPDATED', '2026-12-01T00:00:00+00:00'),"
        "('i2', 'casa', 'Outro Sintetico', 'LOGIN_ERROR', '2027-06-01T00:00:00+00:00');"
        "INSERT INTO accounts (id, item_id, kind, name, number_masked) VALUES "
        "('chk', 'i1', 'checking', 'Conta Sintetica', '****0001'),"
        "('card', 'i1', 'credit_card', 'Cartao Sintetico', '****0002');"
        "INSERT INTO sync_runs (profile_id, started_at, finished_at, status) VALUES "
        "('casa', '2026-11-15T06:00:00+00:00', '2026-11-15T06:01:00+00:00', 'ok');"
        "INSERT INTO bills (id, account_id, due_date, closing_date, total_cents, synced_at) "
        "VALUES ('b1', 'card', '2026-11-20', '2026-11-13', 300000, 'x');"
        "INSERT INTO bill_payments VALUES ('b1', 0, '2026-11-14', 50000, 'OTHER', 'PIX');"
        "INSERT INTO investments (id, profile_id, item_id, source, type, name, gross_cents, "
        "due_date, synced_at) VALUES ('inv', 'casa', 'i1', 'pluggy', 'FIXED_INCOME', "
        "'CDB SINTETICO', 1000000, '2026-11-25', 'x');"
    )
    for month, desc in (("08", "MERCADO A"), ("09", "MERCADO B"), ("10", "MERCADO C")):
        add_tx(c, f"2026-{month}-05", -200_00, desc, "Mercado")
    add_tx(c, "2026-11-04", -400_00, "MERCADO D", "Mercado")
    add_tx(c, "2026-11-12", -500_00, "MERCADO E", "Mercado")
    for month in ("09", "10", "11"):
        add_tx(c, f"2026-{month}-12", -39_90, "STREAMING NOVO", "Assinaturas")
    for month, cents in (("07", -20_00), ("08", -20_00), ("09", -20_00), ("10", -20_00)):
        add_tx(c, f"2026-{month}-10", cents, "APP ANTIGO", "Assinaturas")
    add_tx(c, "2026-11-10", -21_90, "APP ANTIGO", "Assinaturas")
    add_tx(c, "2026-11-14", -80_00, "LOJA SINTETICA", "Compras", account="card")
    c.commit()
    yield c
    c.close()


def tools() -> GranaTools:
    return GranaTools(config.db_path(), lambda: TODAY)


def test_weekly_digest(conn: sqlite3.Connection) -> None:
    board.set_budget(conn, "Mercado", 1000)
    out = tools().weekly_digest()
    assert (out["days"], out["until"]) == (14, "2026-11-29")
    assert [b["remaining"]["cents"] for b in out["bills_due"]] == [2500_00]
    assert [e["name"] for e in out["investment_deadlines"]] == ["CDB SINTETICO"]
    assert out["open_bills"][0]["estimated"]["cents"] == 80_00
    week = out["week"]
    assert (week["from"], week["to"]) == ("2026-11-09", "2026-11-15")
    assert week["total_cents"] == 500_00 + 39_90 + 21_90 + 80_00
    assert out["category_alerts"] == [
        {"category": "Mercado", "month_to_date_cents": 900_00, "average_cents": 200_00}
    ]
    assert {(r["kind"], r["merchant"]) for r in out["recurring_alerts"]} == {
        ("nova", "STREAMING NOVO"),
        ("preço mudou", "APP ANTIGO"),
    }
    assert out["budget_alerts"][0]["pct"] == 90.0
    warnings = out["sync"]["warnings"]
    assert any("Banco Sintetico expira em 16 dias" in w for w in warnings)
    assert any("LOGIN_ERROR" in w for w in warnings)
    text = out["text"]
    assert text.startswith("# Resumo semanal · 15/11/2026")
    assert "20/11 (em 5 dias): Cartao Sintetico ****0002, fatura de R$ 3.000,00" in text
    assert "falta pagar R$ 2.500,00" in text
    assert "25/11 (em 10 dias): CDB SINTETICO, vencimento, R$ 10.000,00" in text
    assert "APP ANTIGO mudou de preço: R$ 21,90 (antes R$ 20,00)" in text
    assert "Orçamento de Mercado: R$ 900,00 de R$ 1.000,00 (90%)" in text
    assert "1 fatura(s) a vencer (R$ 2.500,00)" in out["summary"]
    assert "4 alerta(s) fora do padrão" in out["summary"]
    assert tools().weekly_digest(1)["days"] == 7
    assert tools().weekly_digest(99)["days"] == 31


def test_weekly_digest_quiet_week(conn: sqlite3.Connection) -> None:
    out = GranaTools(config.db_path(), lambda: date(2027, 3, 10)).weekly_digest()
    assert out["category_alerts"] == [] and out["recurring_alerts"] == []
    assert "Nada fora do padrão" in out["text"]
    assert "Fatura aberta de Cartao Sintetico ****0002: ~R$ 80,00" in out["text"]
    assert any("Último sync com sucesso em 15/11" in w for w in out["sync"]["warnings"])
    assert any("EXPIROU" in w for w in out["sync"]["warnings"])


def test_digest_command(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[str, str]] = []

    def fake_notify(title: str, text: str) -> bool:
        sent.append((title, text))
        return True

    monkeypatch.setattr(cli, "notify", fake_notify)
    runner = CliRunner()
    shown = runner.invoke(cli.app, ["digest"])
    assert shown.exit_code == 0 and "# Resumo semanal" in shown.output
    target = tmp_path / "resumo.md"
    saved = runner.invoke(cli.app, ["digest", "--output", str(target), "--notify"])
    assert saved.exit_code == 0
    assert target.read_text(encoding="utf-8").startswith("# Resumo semanal")
    assert sent and sent[0][0] == "grana" and sent[0][1].startswith("Resumo de")


def test_digest_command_without_database() -> None:
    result = CliRunner().invoke(cli.app, ["digest"])
    assert result.exit_code == 1
    assert "grana-mcp sync" in result.output


def test_notify_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert cli.notify("grana", "texto") is False
