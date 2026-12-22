"""Card settlement over a synthetic SQLite. All data is synthetic."""

from __future__ import annotations

import itertools
import sqlite3
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from typer.testing import CliRunner

from grana_mcp import cli, config
from grana_mcp.analytics import settlement as st
from grana_mcp.server import GranaTools
from grana_mcp.store import db

TODAY = date(2026, 11, 30)
_ids = itertools.count(1)


def add_tx(
    conn: sqlite3.Connection,
    account: str,
    posted: str,
    cents: int,
    desc: str,
    *,
    bill: str | None = None,
    card: str | None = None,
    **kw: object,
) -> str:
    tx_id = f"t{next(_ids)}"
    conn.execute(
        "INSERT INTO transactions (id, account_id, profile_id, posted_date, amount_cents, "
        "description_raw, category, excluded_reason, installment_number, installment_total, "
        "card_number, bill_id, counterpart_doc_hash, counterpart_doc_type, operation_type, "
        "status, source, synced_at) VALUES "
        "(?, ?, 'casa', ?, ?, ?, 'Compras', ?, ?, ?, ?, ?, ?, ?, ?, 'POSTED', 'pluggy', 'x')",
        (tx_id, account, posted, cents, desc, kw.get("excluded"), kw.get("n"), kw.get("total"),
         card, bill, kw.get("doc"), kw.get("doc_type"), kw.get("op")),
    )  # fmt: skip
    return tx_id


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(config.db_path())
    c.executescript(
        "INSERT INTO profiles VALUES ('casa', 'Casa', 'x');"
        "INSERT INTO people (id, display_name, created_at) VALUES "
        "('pf', 'Titular', 'x'), ('mae', 'Mae', 'x'),"
        "('bia', 'Bia', 'x');"
        "UPDATE people SET pays_back = 1 WHERE id IN ('mae', 'bia');"
        "INSERT INTO items (id, profile_id) VALUES ('i1', 'casa');"
        "INSERT INTO accounts (id, item_id, kind, name, number_masked, owner_person_id) VALUES "
        "('chk', 'i1', 'checking', 'Conta', '****0001', 'pf'),"
        "('card', 'i1', 'credit_card', 'Cartao', '****0002', 'pf');"
        "INSERT INTO card_owners VALUES ('card', '1111', 'mae'), ('card', '2222', 'bia'),"
        "('card', '9999', 'pf');"
        "INSERT INTO household_docs (doc_hash, person_id, source) "
        "VALUES ('h-mae', 'mae', 'manual');"
        "INSERT INTO bills (id, account_id, due_date, closing_date, total_cents, synced_at) VALUES "
        "('b9', 'card', '2026-09-15', '2026-09-05', 10000, 'x'),"
        "('b10', 'card', '2026-10-15', '2026-10-05', 73000, 'x'),"
        "('b11', 'card', '2026-11-15', '2026-11-05', 42000, 'x');"
    )
    add_tx(c, "card", "2026-08-20", -100_00, "LOJA A", bill="b9", card="1111")
    add_tx(c, "card", "2026-09-20", -200_00, "LOJA B", bill="b10", card="1111")
    add_tx(c, "card", "2026-09-25", 50_00, "ESTORNO LOJA B", bill="b10", card="1111")
    add_tx(c, "card", "2026-09-21", -80_00, "LOJA C", bill="b10", card="2222")
    add_tx(c, "card", "2026-09-22", -500_00, "LOJA DO TITULAR", bill="b10", card="9999")
    add_tx(c, "card", "2026-10-01", 730_00, "PAGAMENTO RECEBIDO", bill="b10",
           op="PAGAMENTO_FATURA", excluded="card_bill_payment")  # fmt: skip
    add_tx(c, "card", "2026-10-20", -300_00, "MOVEIS SINTETICOS 1/3", bill="b11", card="1111",
           n=1, total=3)  # fmt: skip
    add_tx(c, "card", "2026-11-20", -300_00, "MOVEIS SINTETICOS 2/3", card="1111", n=2, total=3)
    add_tx(c, "card", "2026-12-20", -300_00, "MOVEIS SINTETICOS 3/3", card="1111", n=3, total=3)
    add_tx(c, "card", "2026-10-22", -120_00, "LOJA D", bill="b11", card="2222")
    # Repayments into the holder's account.
    add_tx(c, "chk", "2026-09-10", 100_00, "PIX RECEBIDO", doc="h-mae", doc_type="CPF", op="PIX",
           excluded="internal_transfer")  # fmt: skip
    add_tx(c, "chk", "2026-10-12", 150_00, "PIX RECEBIDO", doc="h-mae", doc_type="CPF", op="PIX",
           excluded="internal_transfer")  # fmt: skip
    add_tx(c, "chk", "2026-10-10", 80_00, "PIX RECEBIDO", op="PIX", doc="h-x", doc_type="CPF")
    add_tx(c, "chk", "2026-11-08", 120_00, "PIX EMPRESA", op="PIX", doc="h-y", doc_type="CNPJ")
    add_tx(c, "chk", "2026-11-09", 999_00, "PIX RECEBIDO", op="PIX")
    c.commit()
    yield c
    c.close()


def tools() -> GranaTools:
    return GranaTools(config.db_path(), lambda: TODAY)


def people(conn: sqlite3.Connection) -> dict[str, st.Settlement]:
    return {s.person: s for s in st.compute(conn, TODAY)[0]}


def owed(s: st.Settlement) -> list[tuple[str, int, int]]:
    return [(b.bill_id, b.owed_cents, b.open_cents) for b in s.bills]


# --- pure parts ---


def test_shares_and_fingerprint() -> None:
    assert st.shares(-100_00, "mae", []) == [("mae", 100_00)]
    assert st.shares(-100_00, "mae", [("pf", 30_00)]) == [("pf", 30_00), ("mae", 70_00)]
    assert st.shares(-100_00, "mae", [("pf", 150_00)]) == [("pf", 100_00)]

    def fp(posted: str, desc: str, n: int | None = None, card: str = "1111") -> str:
        row: dict[str, object] = {"account_id": "card", "card_number": card,
                                  "posted_date": posted, "amount_cents": -300_00,
                                  "description_raw": desc, "installment_number": n,
                                  "installment_total": 3 if n else None}  # fmt: skip
        return st.fingerprint(row)

    first = fp("2026-10-20", "MOVEIS SINTETICOS 1/3", 1)
    assert first == fp("2026-11-20", "MOVEIS SINTETICOS 2/3", 2)
    assert first != fp("2026-11-20", "MOVEIS SINTETICOS 1/3", 1)  # another purchase, next month
    assert first != fp("2026-10-20", "MOVEIS SINTETICOS 1/3", 1, card="2222")
    assert fp("2026-10-20", "X") != fp("2026-10-21", "X")


def test_allocate_pays_oldest_first_and_keeps_credit() -> None:
    a = st.BillShare("a", "c", date(2026, 1, 5), date(2026, 1, 15), purchases_cents=100)
    b = st.BillShare("b", "c", date(2026, 2, 5), date(2026, 2, 15), purchases_cents=200)
    s = st.Settlement("x", "X", ["pf"], [a, b], [st.Repayment(date(2026, 2, 10), 150, st.MANUAL)])
    st.allocate(s)
    assert (a.open_cents, b.open_cents, s.balance_cents) == (0, 150, 150)
    s.repayments.append(st.Repayment(date(2026, 2, 11), 400, st.MANUAL))
    a.paid_cents = b.paid_cents = 0
    st.allocate(s)
    assert (b.open_cents, s.credit_cents, s.balance_cents) == (0, 250, -250)
    early = st.Settlement("x", "X", ["pf"], [st.BillShare("c", "c", date(2026, 3, 5),
                          date(2026, 3, 15), purchases_cents=50)],
                          [st.Repayment(date(2026, 3, 1), 80, st.MANUAL)])  # fmt: skip
    st.allocate(early)
    assert early.balance_cents == -30


# --- settlement ---


def test_settlement_per_bill_with_refunds_and_installments(conn: sqlite3.Connection) -> None:
    got = people(conn)
    assert set(got) == {"mae", "bia"}  # the holder's own card is not a debt
    mae = got["mae"]
    assert owed(mae) == [("b9", 100_00, 0), ("b10", 150_00, 0), ("b11", 300_00, 300_00)]
    assert [r.how for r in mae.repayments] == [st.BY_DOCUMENT, st.BY_DOCUMENT]
    assert mae.balance_cents == 300_00
    overdue = mae.overdue(TODAY)
    assert overdue is not None and overdue.bill_id == "b11"
    assert st.upcoming_installments(conn, TODAY, "mae") == {"2026-12": 300_00}


def test_repayment_by_amount_when_person_has_no_document(conn: sqlite3.Connection) -> None:
    bia = people(conn)["bia"]
    assert not bia.has_document
    assert [(r.how, r.cents) for r in bia.repayments] == [(st.BY_AMOUNT, 80_00)]
    # The CNPJ credit with the same amount as b11 is not a repayment.
    assert owed(bia) == [("b10", 80_00, 0), ("b11", 120_00, 120_00)]


def test_manual_repayment_and_clear(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE people SET pays_back = 0 WHERE id = 'bia'")
    msg = st.record_repayment(conn, "Bia", TODAY, amount=200, when="2026-11-25", note="dinheiro")
    assert "R$ 200,00" in msg
    assert people(conn)["bia"].balance_cents == -80_00
    st.record_repayment(conn, "mae", TODAY, clear=True, when="2026-11-20")
    mae = people(conn)["mae"]
    assert mae.balance_cents == 0 and mae.repayments[-1].how == st.CLEARED
    with pytest.raises(st.SettlementError):
        st.record_repayment(conn, "bia", TODAY)
    with pytest.raises(st.SettlementError):
        st.record_repayment(conn, "bia", TODAY, amount=10, when="2026-12-31")
    with pytest.raises(st.SettlementError):
        st.record_repayment(conn, "ninguem", TODAY, amount=10)


def test_split_and_reassign(conn: sqlite3.Connection) -> None:
    ids = {r[1]: r[0] for r in conn.execute("SELECT id, description_raw FROM transactions")}
    st.split_purchase(conn, ids["LOJA D"], "pf")
    assert owed(people(conn)["bia"]) == [("b10", 80_00, 0)]
    st.split_purchase(conn, ids["LOJA DO TITULAR"], "mae", amount=100)
    assert owed(people(conn)["mae"])[1] == ("b10", 250_00, 100_00)
    msg = st.split_purchase(conn, ids["MOVEIS SINTETICOS 1/3"], "bia", amount=100)
    assert "por parcela" in msg
    assert owed(people(conn)["bia"])[-1] == ("b11", 100_00, 100_00)
    assert st.upcoming_installments(conn, TODAY, "mae") == {"2026-12": 200_00}
    assert st.upcoming_installments(conn, TODAY, "bia") == {"2026-12": 100_00}
    with pytest.raises(st.SettlementError):
        st.split_purchase(conn, ids["LOJA DO TITULAR"], "bia", amount=450)
    with pytest.raises(st.SettlementError):
        st.split_purchase(conn, ids["PIX EMPRESA"], "bia")
    st.split_purchase(conn, ids["LOJA DO TITULAR"], "-")
    assert owed(people(conn)["mae"])[1] == ("b10", 150_00, 0)


def test_tool_and_digest(conn: sqlite3.Connection) -> None:
    out = tools().additional_cards()
    by = {p["person"]: p for p in out["people"]}
    assert by["Mae"]["balance"]["cents"] == 300_00
    assert by["Mae"]["overdue_since"] == "2026-11-15"
    assert [i["amount"]["cents"] for i in by["Mae"]["last_bill_items"]] == [-300_00]
    assert by["Mae"]["upcoming_installments"]["2026-12"]["cents"] == 300_00
    assert "Mae deve R$ 300,00" in out["summary"]
    assert [b["paid"]["cents"] for b in by["Bia"]["bills"]] == [0, 80_00]
    assert tools().additional_cards("bia")["people"][0]["person"] == "Bia"
    with pytest.raises(ToolError):
        tools().additional_cards("pf")

    d = tools().weekly_digest()
    assert {a["person"] for a in d["settlement_alerts"]} == {"Mae", "Bia"}
    assert "Mae deve R$ 300,00 dos cartões" in d["text"]

    tools().settle_card("bia", amount=120)
    tools().split_card_purchase(by["Mae"]["last_bill_items"][0]["id"], "bia", amount=50)
    after = {p["person"]: p for p in tools().additional_cards()["people"]}
    assert after["Bia"]["balance"]["cents"] == 50_00
    with pytest.raises(ToolError):
        tools().settle_card("bia")


def test_dependents_show_spending_only(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE people SET pays_back = 0")
    conn.commit()
    got = people(conn)
    assert all(not s.pays_back and not s.repayments for s in got.values())
    assert got["mae"].overdue(TODAY) is None
    out = tools().additional_cards()
    mae = next(p for p in out["people"] if p["person"] == "Mae")
    assert "balance" not in mae and "paid" not in mae["bills"][0]
    assert [b["total"]["cents"] for b in mae["bills"]] == [300_00, 150_00, 100_00]
    assert mae["summary"].startswith("Mae: última fatura")
    assert "deve" not in out["summary"]
    assert tools().weekly_digest()["settlement_alerts"] == []
    assert "acerto" in st.set_pays_back(conn, "bia")
    d = tools().weekly_digest()
    assert {a["person"] for a in d["settlement_alerts"]} == {"Bia"}


def test_paired_refund_follows_the_split(conn: sqlite3.Connection) -> None:
    buy = add_tx(conn, "card", "2026-10-21", -60_00, "LOJA E", bill="b11", card="1111",
                 excluded="refund_pair")  # fmt: skip
    back = add_tx(conn, "card", "2026-10-28", 60_00, "ESTORNO E", bill="b11", card="1111",
                  excluded="refund_pair")  # fmt: skip
    conn.execute("UPDATE transactions SET excluded_pair_id = ? WHERE id = ?", (back, buy))
    conn.execute("UPDATE transactions SET excluded_pair_id = ? WHERE id = ?", (buy, back))
    conn.commit()
    st.split_purchase(conn, buy, "bia")
    got = people(conn)
    assert owed(got["mae"])[-1] == ("b11", 300_00, 300_00)
    assert owed(got["bia"])[-1] == ("b11", 120_00, 120_00)


def test_document_repayment_before_first_closing(conn: sqlite3.Connection) -> None:
    add_tx(conn, "chk", "2026-08-30", 40_00, "PIX RECEBIDO", doc="h-mae", doc_type="CPF",
           op="PIX", excluded="internal_transfer")  # fmt: skip
    conn.commit()
    assert people(conn)["mae"].balance_cents == 260_00


def test_amount_match_needs_a_person_document(conn: sqlite3.Connection) -> None:
    add_tx(conn, "chk", "2026-11-10", 120_00, "TED RECEBIDA", op="TED")
    conn.commit()
    assert people(conn)["bia"].balance_cents == 120_00


def test_card_without_holder_is_skipped(conn: sqlite3.Connection) -> None:
    conn.execute("UPDATE accounts SET owner_person_id = NULL")
    conn.commit()
    got, warnings = st.compute(conn, TODAY)
    assert got == [] and "não tem dono definido" in warnings[0]


def test_missing_card_number_warns(conn: sqlite3.Connection) -> None:
    add_tx(conn, "card", "2026-10-25", -40_00, "SEM FINAL", bill="b11")
    conn.commit()
    _, warnings = st.compute(conn, TODAY)
    assert len(warnings) == 1 and "sem o final do cartão" in warnings[0]


def test_nothing_without_additional_cards(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM card_owners WHERE person_id != 'pf'")
    conn.commit()
    out: dict[str, Any] = tools().additional_cards()
    assert out["people"] == [] and "Nenhum cartão adicional" in out["summary"]
    d = tools().weekly_digest()
    assert d["settlement_alerts"] == []
    assert "cartões" not in d["text"].split("## Fora do padrão")[1]


def test_cli(conn: sqlite3.Connection) -> None:
    runner = CliRunner()
    off = runner.invoke(cli.app, ["card", "pays-back", "mae", "--nao"])
    assert off.exit_code == 0, off.output
    assert "Mae: última fatura" in runner.invoke(cli.app, ["card", "summary"]).output
    assert runner.invoke(cli.app, ["card", "pays-back", "mae"]).exit_code == 0
    shown = runner.invoke(cli.app, ["card", "summary"])
    assert shown.exit_code == 0, shown.output
    assert "Mae deve R$ 300,00" in shown.output
    done = runner.invoke(
        cli.app, ["card", "settle", "mae", "--valor", "300", "--data", "2026-11-20"]
    )
    assert done.exit_code == 0, done.output
    tx = conn.execute("SELECT id FROM transactions WHERE description_raw = 'LOJA C'").fetchone()[0]
    moved = runner.invoke(cli.app, ["card", "split", tx, "Mae"])
    assert moved.exit_code == 0, moved.output
    assert [b.bill_id for b in people(conn)["bia"].bills] == ["b11"]
    bad = runner.invoke(cli.app, ["card", "settle", "mae"])
    assert bad.exit_code == 1
