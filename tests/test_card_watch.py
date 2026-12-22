"""Additional cards above the expected spending. All data is synthetic."""

from __future__ import annotations

import itertools
import sqlite3
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from typer.testing import CliRunner

from grana_mcp import cli, config
from grana_mcp.analytics import card_watch
from grana_mcp.analytics import settlement as st
from grana_mcp.server import GranaTools
from grana_mcp.store import db

TODAY = date(2026, 11, 30)
_ids = itertools.count(1)


def add_tx(
    conn: sqlite3.Connection, posted: str, cents: int, bill: str | None = None,
    card: str = "1111", account: str = "card", **kw: object,
) -> str:  # fmt: skip
    tx_id = f"t{next(_ids)}"
    conn.execute(
        "INSERT INTO transactions (id, account_id, profile_id, posted_date, amount_cents, "
        "description_raw, category, excluded_reason, installment_number, installment_total, "
        "card_number, bill_id, operation_type, status, source, synced_at) VALUES "
        "(?, ?, 'casa', ?, ?, ?, 'Compras', ?, ?, ?, ?, ?, ?, 'POSTED', 'pluggy', 'x')",
        (tx_id, account, posted, cents, f"LOJA {tx_id}", kw.get("excluded"), kw.get("n"),
         kw.get("total"), card, bill, kw.get("op")),
    )  # fmt: skip
    conn.commit()
    return tx_id


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(config.db_path())
    c.executescript(
        "INSERT INTO profiles VALUES ('casa', 'Casa', 'x');"
        "INSERT INTO people (id, display_name, created_at) VALUES "
        "('pf', 'Titular', 'x'), ('mae', 'Mae', 'x'), ('bia', 'Bia', 'x');"
        "INSERT INTO items (id, profile_id) VALUES ('i1', 'casa');"
        "INSERT INTO accounts (id, item_id, kind, name, number_masked, owner_person_id) VALUES "
        "('card', 'i1', 'credit_card', 'Cartao', '****0002', 'pf'),"
        "('other', 'i1', 'credit_card', 'Outro', '****0003', 'pf');"
        "INSERT INTO card_owners VALUES ('card', '1111', 'mae'), ('card', '2222', 'bia'),"
        "('other', '3333', 'mae');"
    )
    for m in (8, 9, 10, 11):
        c.execute(
            "INSERT INTO bills (id, account_id, due_date, closing_date, total_cents, synced_at) "
            "VALUES (?, 'card', ?, ?, 100000, 'x')",
            (f"b{m}", f"2026-{m:02d}-15", f"2026-{m:02d}-05"),
        )
        add_tx(c, f"2026-{m - 1:02d}-20", -200_00, f"b{m}")
        add_tx(c, f"2026-{m - 1:02d}-21", -900_00, f"b{m}", card="9999")
    yield c
    c.close()


def tools() -> GranaTools:
    return GranaTools(config.db_path(), lambda: TODAY)


def alerts() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = tools().weekly_digest()["card_use_alerts"]
    return found


def test_usual_is_the_median_of_recent_bills() -> None:
    assert card_watch.usual([100, 100]) is None
    assert card_watch.usual([100, 900, 200]) == 200
    assert card_watch.usual([9_000, 1, 1, 1, 1, 1, 1]) == 1


def test_open_bill_far_above_usual(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-11-10", -340_00)
    assert alerts() == []  # +70%, but less than R$ 150 more
    add_tx(conn, "2026-11-12", -60_00)
    text = tools().weekly_digest()["text"]
    assert (
        "Cartões de Mae: R$ 400,00 na fatura aberta (fecha por volta de 05/12), bem acima "
        "do costume, de R$ 200,00 por fatura." in text
    )
    assert "1 alerta(s)" in tools().weekly_digest()["summary"]
    add_tx(conn, "2026-11-13", 60_00)  # a partial refund
    assert alerts() == []


def test_expected_amount_replaces_the_usual(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-11-10", -500_00)
    assert "R$ 500,00" in tools().set_expected_card_spending("Mae", 500)["summary"]
    assert alerts() == []
    add_tx(conn, "2026-11-11", -1)
    [a] = alerts()
    assert (a["person"], a["spent"]["cents"], a["expected"]["cents"]) == ("Mae", 500_01, 500_00)
    assert "acima do gasto esperado de R$ 500,00" in tools().weekly_digest()["text"]
    st.set_expected_card_spending(conn, "mae", 0)
    assert alerts()[0]["expected"] is None
    with pytest.raises(st.SettlementError):
        st.set_expected_card_spending(conn, "mae", -10)


def test_payments_and_holder_are_ignored(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-11-10", -5000_00, card="9999")
    add_tx(conn, "2026-11-11", -600_00)
    add_tx(conn, "2026-11-12", 500_00, op="PAGAMENTO_FATURA")
    assert [(a["person"], a["spent"]["cents"]) for a in alerts()] == [("Mae", 600_00)]


def test_expected_installment_counts_on_the_open_bill(conn: sqlite3.Connection) -> None:
    st.set_expected_card_spending(conn, "bia", 100)
    add_tx(conn, "2026-10-25", -120_00, "b11", card="2222", n=1, total=3)
    assert [(a["person"], a["spent"]["cents"]) for a in alerts()] == [("Bia", 120_00)]


def test_new_card_has_no_usual_but_obeys_an_expected_amount(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-11-10", -900_00, card="2222")
    assert alerts() == []
    st.set_expected_card_spending(conn, "bia", 800)
    assert [a["person"] for a in alerts()] == ["Bia"]


def test_cards_of_two_accounts_are_summed(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT INTO bills (id, account_id, due_date, closing_date, total_cents, synced_at) "
        "VALUES ('o11', 'other', '2026-11-20', '2026-11-10', 0, 'x')"
    )
    st.set_expected_card_spending(conn, "mae", 500)
    add_tx(conn, "2026-11-12", -300_00)
    add_tx(conn, "2026-11-13", -300_00, card="3333", account="other")
    assert [a["spent"]["cents"] for a in alerts()] == [600_00]


def test_bill_that_just_closed_is_checked(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-10-28", -700_00, "b11")
    use = card_watch.compute(conn, date(2026, 11, 9))["mae"]
    assert (use.checked_cents, use.usual_cents, use.over) == (900_00, 200_00, True)
    assert use.just_closed == date(2026, 11, 5)
    later = card_watch.compute(conn, date(2026, 11, 12))["mae"]
    assert later.just_closed is None and not later.over


def test_additional_cards_and_cli(conn: sqlite3.Connection) -> None:
    add_tx(conn, "2026-11-10", -100_00)
    runner = CliRunner()
    done = runner.invoke(cli.app, ["card", "expected", "mae", "350"])
    assert done.exit_code == 0, done.output
    [mae] = tools().additional_cards()["people"]
    assert mae["open_bill"]["total"]["cents"] == 100_00
    assert mae["open_bill"]["closing_estimate"] == "2026-12-05"
    assert "fatura aberta em R$ 100,00 (gasto esperado de R$ 350,00)" in mae["summary"]
    assert runner.invoke(cli.app, ["card", "expected", "ninguem", "10"]).exit_code == 1
