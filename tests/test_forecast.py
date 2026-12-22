"""Cash forecast and commitments over a synthetic SQLite. All data is synthetic."""

from __future__ import annotations

import itertools
import sqlite3
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from grana_mcp import board, config
from grana_mcp.analytics import forecast as fc
from grana_mcp.pipeline import recurring as rec
from grana_mcp.server import GranaTools
from grana_mcp.store import db

TODAY = date(2026, 11, 15)
_ids = itertools.count(1)


def add_tx(
    conn: sqlite3.Connection,
    account: str,
    posted: str,
    cents: int,
    desc: str,
    category: str = "Outros",
    **kw: object,
) -> str:
    tx_id = f"t{next(_ids)}"
    conn.execute(
        "INSERT INTO transactions (id, account_id, profile_id, posted_date, amount_cents, "
        "description_raw, description_clean, category, excluded_reason, excluded_pair_id, "
        "installment_number, installment_total, card_number, status, source, synced_at) "
        "VALUES (?, ?, 'casa', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'POSTED', 'pluggy', 'x')",
        (tx_id, account, posted, cents, desc, desc, category, kw.get("excluded"),
         kw.get("pair"), kw.get("n"), kw.get("total"), kw.get("card")),
    )  # fmt: skip
    return tx_id


def transfer(conn: sqlite3.Connection, posted: str, cents: int) -> None:
    """Pró-labore: PJ -> PF, already marked as an internal transfer by the dedupe."""
    out_id = add_tx(conn, "chk-pj", posted, -cents, "PIX ENVIADO", excluded="internal_transfer")
    in_id = add_tx(conn, "chk-pf", posted, cents, "PIX RECEBIDO", excluded="internal_transfer",
                   pair=out_id)  # fmt: skip
    conn.execute("UPDATE transactions SET excluded_pair_id = ? WHERE id = ?", (in_id, out_id))


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(config.db_path())
    c.executescript(
        "INSERT INTO profiles VALUES ('casa', 'Casa', 'x');"
        "INSERT INTO people (id, display_name, created_at) VALUES "
        "('pf', 'Pessoa PF', 'x'), ('pj', 'Empresa PJ', 'x'),"
        "('mae', 'Mae', 'x');"
        "INSERT INTO items (id, profile_id) VALUES ('i-pf', 'casa'), ('i-pj', 'casa');"
        "INSERT INTO accounts (id, item_id, kind, name, number_masked, owner_person_id, "
        "balance_cents, balance_as_of) VALUES "
        "('chk-pf', 'i-pf', 'checking', 'Conta PF', '****0001', 'pf', 200000, '2026-11-15'),"
        "('chk-pj', 'i-pj', 'checking', 'Conta PJ', '****0002', 'pj', 1000000, '2026-11-15'),"
        "('card', 'i-pf', 'credit_card', 'Cartao', '****0003', 'pf', 0, '2026-11-15');"
        "INSERT INTO card_owners VALUES ('card', '1234', 'mae');"
        "INSERT INTO bills (id, account_id, due_date, closing_date, total_cents, synced_at) "
        "VALUES ('b1', 'card', '2026-11-20', '2026-11-13', 250000, 'x');"
        "INSERT INTO loans (id, profile_id, item_id, kind, type, product_name, currency, "
        "installments_total, installments_paid, remaining, remaining_unit, synced_at) VALUES "
        "('loan', 'casa', 'i-pf', 'FINANCING', 'AQUISICAO_BENS_VEICULOS_AUTOMOTORES', "
        "'Financiamento', 'BRL', 48, 46, 2, 'MONTH', 'x');"
    )
    for day, cents in (("07-20", 3000_00), ("08-21", 3100_00), ("09-19", 3000_00),
                       ("10-20", 3050_00)):  # fmt: skip
        add_tx(c, "chk-pf", f"2026-{day}", cents, "SALARIO EMPRESA SINTETICA LTDA", "Salário")
    add_tx(c, "chk-pf", "2026-08-02", 1000_00, "CLIENTE AVULSO LTDA", "Receitas")
    add_tx(c, "chk-pf", "2026-10-25", 7000_00, "CLIENTE AVULSO LTDA", "Receitas")
    for month in ("06", "07", "08", "09", "10", "11"):
        add_tx(c, "chk-pf", f"2026-{month}-10", -2000_00, "ALUGUEL IMOB SINTETICA", "Moradia")
    for month in ("08", "09", "10"):
        add_tx(c, "chk-pf", f"2026-{month}-25", -100_00, "ACADEMIA SINTETICA", "Saúde")
        add_tx(c, "card", f"2026-{month}-12", -39_90, "STREAMING SINTETICO", "Assinaturas")
        add_tx(c, "chk-pj", f"2026-{month}-28", 8000_00, "CLIENTE PJ SINTETICO LTDA", "Receitas")
    for month in ("08", "09", "10", "11"):
        add_tx(c, "chk-pf", f"2026-{month}-05", -3237_00, "FINANCIAMENTO VEICULO", "Financiamento")
        transfer(c, f"2026-{month}-05", 5000_00)
    for i, month in enumerate(("08", "09", "10", "11")):
        c.execute(
            "INSERT INTO loan_payments VALUES ('loan', ?, ?, 323700, 0)",
            (i, f"2026-{month}-05"),
        )
    add_tx(c, "chk-pf", "2026-11-03", -300_00, "MERCADO SINTETICO", "Mercado")
    add_tx(c, "card", "2026-11-14", -200_00, "LOJA SINTETICA", "Compras", card="1234")
    add_tx(c, "card", "2026-12-14", -300_00, "LOJA PARCELADA", "Compras", n=2, total=3,
           card="1234")  # fmt: skip
    add_tx(c, "card", "2027-01-14", -300_00, "LOJA PARCELADA", "Compras", n=3, total=3,
           card="1234")  # fmt: skip
    add_tx(c, "card", "2026-12-14", -100_00, "OUTRA PARCELADA", "Compras", n=2, total=2)
    c.commit()
    yield c
    c.close()


def tools() -> GranaTools:
    return GranaTools(config.db_path(), lambda: TODAY)


def by_person(out: dict[str, Any], key: str = "forecasts") -> dict[str, dict[str, Any]]:
    return {f["person"]: f for f in out[key]}


# --- pure parts ---


def test_income_detection_tolerates_shifting_dates_and_amounts() -> None:
    days = [date(2026, 7, 3), date(2026, 8, 7), date(2026, 9, 4), date(2026, 10, 8)]
    amounts = [2900_00, 3400_00, 2900_00, 3300_00]
    charges = [
        rec.Charge("salario", "SALARIO", "Salário", d, a)
        for d, a in zip(days, amounts, strict=True)
    ]
    assert rec.detect(charges, TODAY) == []  # ±10% is too tight for income
    [s] = rec.detect(charges, TODAY, rec.INCOME_TOLERANCE)
    assert s.median_cents == 3100_00
    assert s.interval_days == 32


def test_irregular_income_is_not_a_series() -> None:
    charges = [
        rec.Charge("cliente", "CLIENTE", "Receitas", date(2026, 7, 1), 1000_00),
        rec.Charge("cliente", "CLIENTE", "Receitas", date(2026, 8, 20), 6000_00),
        rec.Charge("cliente", "CLIENTE", "Receitas", date(2026, 9, 5), 2500_00),
        rec.Charge("cliente", "CLIENTE", "Receitas", date(2026, 10, 30), 4000_00),
    ]
    assert rec.detect(charges, TODAY, rec.INCOME_TOLERANCE) == []


def series(next_expected: date, interval: int = 30) -> rec.Series:
    return rec.Series("k", "K", "Outros", 3, next_expected - timedelta(days=interval), 100,
                      100, 100, next_expected, True, interval)  # fmt: skip


def test_upcoming_dates() -> None:
    until = date(2026, 12, 31)
    assert fc.upcoming(series(date(2026, 11, 20)), TODAY, until, 5) == [
        date(2026, 11, 20),
        date(2026, 12, 20),
    ]
    late = fc.upcoming(series(date(2026, 11, 12)), TODAY, until, 5)
    assert late == [TODAY, date(2026, 12, 12)]
    too_late = fc.upcoming(series(date(2026, 11, 1)), TODAY, until, 5)
    assert too_late == [date(2026, 12, 1), date(2026, 12, 31)]
    assert fc.is_late(series(date(2026, 11, 1)), TODAY, 7)


def test_walk_finds_lowest_point_and_first_negative() -> None:
    events = [
        fc.Event(date(2026, 11, 20), -2500_00, fc.BILL, "fatura"),
        fc.Event(date(2026, 11, 25), 3000_00, fc.INCOME, "salário"),
    ]
    w = fc.walk(2000_00, events, TODAY)
    assert (w.end_cents, w.lowest_date, w.lowest_cents) == (2500_00, date(2026, 11, 20), -500_00)
    assert w.first_negative == date(2026, 11, 20)


def test_variable_spending_spreads_what_is_left_minus_recurring() -> None:
    budgets = [fc.Budget("Saúde", 1000_00, 300_00)]
    academy = [fc.Event(date(2026, 11, 24), -100_00, fc.RECURRING, "academia", "Saúde > Academia")]
    events = fc.variable_spending(budgets, academy, TODAY, date(2026, 11, 30))
    assert len(events) == 15
    assert -sum(e.cents for e in events) == 600_00
    nxt = fc.variable_spending(budgets, [], TODAY, date(2026, 12, 15))
    assert -sum(e.cents for e in nxt) == 700_00 + round(1000_00 * 15 / 31)


# --- tool ---


def test_forecast_per_person(conn: sqlite3.Connection) -> None:
    board.set_budget(conn, "Mercado", 1000, person="pf")
    out = tools().cash_forecast()
    assert out["until"] == "2026-11-30"
    people = by_person(out)
    assert set(people) == {"Pessoa PF", "Empresa PJ"}
    pf = people["Pessoa PF"]
    assert pf["starting_balance"]["cents"] == 2000_00
    assert [(i["date"], i["amount"]["cents"]) for i in pf["expected_income"]] == [
        ("2026-11-20", 3025_00)
    ]
    # Card subscription stays inside the bill; rent already went out this month.
    assert [(r["date"], r["label"]) for r in pf["recurring"]] == [
        ("2026-11-25", "ACADEMIA SINTETICA")
    ]
    assert [(b["date"], b["amount"]["cents"], b["kind"]) for b in pf["bills"]] == [
        ("2026-11-20", 2500_00, "fatura")
    ]
    assert pf["variable_spending"]["cents"] == 700_00
    assert pf["with_income"]["end"]["cents"] == 2000_00 + 3025_00 - 2500_00 - 100_00 - 700_00
    without = pf["without_income"]
    assert without["end"]["cents"] == 2000_00 - 2500_00 - 100_00 - 700_00
    assert without["first_negative"] == "2026-11-20"
    assert pf["with_income"]["first_negative"] is None
    assert not any("Sem orçamento" in w for w in pf["warnings"])

    pj = people["Empresa PJ"]
    assert [i["label"] for i in pj["expected_income"]] == ["CLIENTE PJ SINTETICO LTDA"]
    assert any("Sem orçamento cadastrado" in w for w in pj["warnings"])
    assert pj["variable_spending"] is None


def test_internal_transfer_counts_per_person_and_vanishes_when_consolidated(
    conn: sqlite3.Connection,
) -> None:
    out = tools().cash_forecast(until="2026-12-12")
    people = by_person(out)
    pf_income = {(i["date"], i["label"]) for i in people["Pessoa PF"]["expected_income"]}
    assert ("2026-12-05", "Transferência de Empresa PJ") in pf_income
    pj_out = {(r["date"], r["label"]) for r in people["Empresa PJ"]["recurring"]}
    assert ("2026-12-05", "Transferência para Pessoa PF") in pj_out

    [total] = tools().cash_forecast(until="2026-12-12", consolidated=True)["forecasts"]
    assert total["starting_balance"]["cents"] == 12000_00
    labels = {i["label"] for i in total["expected_income"] + total["recurring"]}
    assert not any(label.startswith("Transferência") for label in labels)
    assert "ALUGUEL IMOB SINTETICA" in labels


def test_forecast_filters_one_person_and_validates_until(conn: sqlite3.Connection) -> None:
    out = tools().cash_forecast(person="empresa pj")
    assert [f["person"] for f in out["forecasts"]] == ["Empresa PJ"]
    assert [c["person"] for c in out["commitments"]] == ["Empresa PJ"]
    with pytest.raises(ToolError):
        tools().cash_forecast(until="2027-03-01")
    with pytest.raises(ToolError):
        tools().cash_forecast(person="ninguém")


def test_balance_warnings(conn: sqlite3.Connection) -> None:
    conn.executescript(
        "UPDATE accounts SET balance_as_of = '2026-11-10T09:00:00+00:00' WHERE id = 'chk-pf';"
        "INSERT INTO accounts (id, item_id, kind, name, owner_person_id) VALUES "
        "('ofx', 'i-pf', 'checking', 'Conta OFX', 'pf');"
    )
    conn.commit()
    pf = by_person(tools().cash_forecast())["Pessoa PF"]
    assert pf["accounts"] == 2 and pf["accounts_with_balance"] == 1
    assert any("é de 10/11" in w for w in pf["warnings"])
    assert any("1 conta(s) sem saldo" in w for w in pf["warnings"])


def test_household_budget_only_in_consolidated(conn: sqlite3.Connection) -> None:
    board.set_budget(conn, "Mercado", 1000)
    pf = by_person(tools().cash_forecast())["Pessoa PF"]
    assert pf["variable_spending"] is None
    assert any("1 orçamento(s) da casa toda" in w for w in pf["warnings"])
    [total] = tools().cash_forecast(consolidated=True)["forecasts"]
    assert total["variable_spending"]["cents"] == 700_00


def test_late_income_warning(conn: sqlite3.Connection) -> None:
    out = GranaTools(config.db_path(), lambda: date(2026, 11, 28)).cash_forecast()
    pf = by_person(out)["Pessoa PF"]
    assert any("Receita esperada não entrou: SALARIO" in w for w in pf["warnings"])


# --- commitments ---


def test_commitments_per_person(conn: sqlite3.Connection) -> None:
    out = by_person(tools().cash_forecast(months=3), "commitments")
    assert set(out) == {"Pessoa PF", "Empresa PJ", "Mae"}
    mae = out["Mae"]
    [item] = mae["items"]
    assert item["kind"] == "parcelas do cartão" and item["ends"] == "2027-01"
    assert {m: v["cents"] for m, v in item["monthly"].items()} == {
        "2026-12": 300_00,
        "2027-01": 300_00,
    }

    pf = out["Pessoa PF"]
    kinds = {(i["kind"], i["label"]): i for i in pf["items"]}
    loan = kinds[("financiamento", "Financiamento de veículo")]
    assert loan["ends"] == "2027-01" and loan["estimate"]
    assert set(loan["monthly"]) == {"2026-12", "2027-01"}
    assert ("recorrente", "FINANCIAMENTO VEICULO") not in kinds  # same as the loan
    assert ("recorrente", "STREAMING SINTETICO") in kinds
    assert ("recorrente", "ALUGUEL IMOB SINTETICA") in kinds
    assert kinds[("parcelas do cartão", "Parcelas no Cartao ****0003")]["ends"] == "2026-12"
    dec = pf["by_month"][0]
    assert dec["month"] == "2026-12"
    assert dec["by_kind"]["financiamento"]["cents"] == 3237_00
    assert dec["by_kind"]["parcelas do cartão"]["cents"] == 100_00
    assert [(e["from"], e["less_per_month"]["cents"]) for e in pf["endings"]] == [
        ("2027-01", 100_00),
        ("2027-02", 3237_00),
    ]
    pj = {i["label"] for i in out["Empresa PJ"]["items"]}
    assert pj == {"Transferência para Pessoa PF"}


def test_consolidated_commitments(conn: sqlite3.Connection) -> None:
    [total] = tools().cash_forecast(months=3, consolidated=True)["commitments"]
    labels = {i["label"] for i in total["items"]}
    assert "Transferência para Pessoa PF" not in labels
    assert total["by_month"][0]["by_kind"]["parcelas do cartão"]["cents"] == 400_00


# --- weekly digest ---


def test_digest_line_only_when_balance_goes_negative(conn: sqlite3.Connection) -> None:
    out = tools().weekly_digest()
    assert out["cash_alerts"] == []
    assert "deve ficar negativo" not in out["text"]

    conn.execute("DELETE FROM transactions WHERE description_raw LIKE 'SALARIO%'")
    conn.commit()
    out = tools().weekly_digest()
    assert [(a["person"], a["first_negative"]) for a in out["cash_alerts"]] == [
        ("Pessoa PF", "2026-11-20")
    ]
    assert "Saldo de Pessoa PF deve ficar negativo em 20/11" in out["text"]


def test_rent_received_from_a_person_is_masked(conn: sqlite3.Connection) -> None:
    for month in ("08", "09", "10"):
        tx = add_tx(conn, "chk-pf", f"2026-{month}-22", 1500_00, "PIX RECEBIDO FULANO SINTETICO")
        conn.execute(
            "UPDATE transactions SET counterpart_doc_type = 'CPF', counterpart_doc_hash = 'h1', "
            "operation_type = 'PIX' WHERE id = ?",
            (tx,),
        )
    conn.commit()
    pf = by_person(tools().cash_forecast())["Pessoa PF"]
    labels = [i["label"] for i in pf["expected_income"]]
    assert rec.PERSON_IN_LABEL in labels
    assert not any("FULANO" in label for label in labels)
