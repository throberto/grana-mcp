"""Withdrawals from a company (PJ): taxes, usual costs and what is left. Synthetic data."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import date

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from typer.testing import CliRunner

from grana_mcp import config
from grana_mcp.analytics import company
from grana_mcp.business_days import easter, is_business_day, next_business_day
from grana_mcp.cli import app
from grana_mcp.pipeline import recurring as rec
from grana_mcp.pipeline.recurring import Charge
from grana_mcp.server import GranaTools
from grana_mcp.store import db

INCOME = {"06": 10000_00, "07": 10000_00, "08": 20000_00, "09": 10000_00, "10": 10000_00,
          "11": 10000_00, "12": 12000_00}  # fmt: skip
_n = iter(range(10_000))


def add(
    conn: sqlite3.Connection,
    account: str,
    posted: str,
    cents: int,
    desc: str,
    category: str = "Outros",
    pair: str | None = None,
) -> str:
    tx = f"w{next(_n)}"
    conn.execute(
        "INSERT INTO transactions (id, account_id, profile_id, posted_date, amount_cents, "
        "description_raw, description_clean, category, excluded_reason, excluded_pair_id, "
        "status, source, synced_at) VALUES (?, ?, 'casa', ?, ?, ?, ?, ?, ?, ?, 'POSTED', "
        "'pluggy', 'x')",
        (tx, account, posted, cents, desc, desc, category, "internal_transfer" if pair else None,
         pair),
    )  # fmt: skip
    return tx


def withdraw(conn: sqlite3.Connection, posted: str, cents: int) -> None:
    credit = add(conn, "chk-pf", posted, cents, "PIX RECEBIDO", pair="?")
    debit = add(conn, "chk-pj", posted, -cents, "PIX ENVIADO", pair=credit)
    conn.execute("UPDATE transactions SET excluded_pair_id = ? WHERE id = ?", (debit, credit))


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    c = db.connect(config.db_path())
    c.executescript(
        "INSERT INTO profiles VALUES ('casa', 'Casa', 'x');"
        "INSERT INTO people (id, display_name, created_at) VALUES "
        "('pf', 'Pessoa PF', 'x'), ('pj', 'Empresa PJ', 'x');"
        "INSERT INTO items (id, profile_id) VALUES ('i-pf', 'casa'), ('i-pj', 'casa');"
        "INSERT INTO accounts (id, item_id, kind, name, owner_person_id, balance_cents, "
        "balance_as_of) VALUES "
        "('chk-pf', 'i-pf', 'checking', 'Conta PF', 'pf', 100000, '2026-12-22'),"
        "('chk-pj', 'i-pj', 'checking', 'Conta PJ', 'pj', 0, '2026-12-22');"
    )
    previous = 0
    for month, cents in INCOME.items():
        # The 1st, moved to the next business day (November 2nd is a holiday).
        first = next_business_day(date(2026, int(month), 1)).isoformat()
        add(c, "chk-pj", first, cents, "CLIENTE SINTETICO LTDA", "Receitas")
        withdraw(c, f"2026-{month}-05", 3000_00)
        add(c, "chk-pj", f"2026-{month}-10", -300_00, f"PLANO SINTETICO {month}A", "Saúde")
        if previous:
            for share in (0.06, 0.04):
                add(c, "chk-pj", f"2026-{month}-15", -round(previous * share), "FISCO SINTETICO",
                    "Impostos e taxas > PJ")  # fmt: skip
        previous = cents
    company.set_partner(c, "pj", "pf")
    c.commit()
    yield c
    c.close()


def tools(day: date) -> GranaTools:
    return GranaTools(config.db_path(), lambda: day)


def balance(conn: sqlite3.Connection, cents: int | None) -> None:
    conn.execute("UPDATE accounts SET balance_cents = ? WHERE id = 'chk-pj'", (cents,))
    conn.commit()


def test_business_days() -> None:
    assert (easter(2026), easter(2027)) == (date(2026, 4, 5), date(2027, 3, 28))
    assert next_business_day(date(2027, 1, 1)) == date(2027, 1, 4)
    assert not is_business_day(date(2026, 2, 17))  # Carnival
    assert not is_business_day(date(2026, 6, 4))  # Corpus Christi
    assert next_business_day(date(2026, 12, 22)) == date(2026, 12, 22)


def test_dates_follow_the_usual_day_and_business_days() -> None:
    days = [date(2026, 10, 1), date(2026, 11, 3), date(2026, 12, 1)]
    [s] = rec.detect([Charge("c", "C", "Receitas", d, 100_00) for d in days], date(2026, 12, 22))
    assert (s.day, s.business_days) == (1, True)
    assert s.next_expected == date(2027, 1, 4)
    dates = rec.expected_dates(s)
    assert [next(dates) for _ in range(3)] == [
        date(2027, 1, 4), date(2027, 2, 1), date(2027, 3, 1)]  # fmt: skip


def test_weekend_charges_do_not_move() -> None:
    days = [date(2026, 8, 15), date(2026, 9, 15), date(2026, 10, 15)]  # August 15th: Saturday
    [s] = rec.detect([Charge("c", "C", "Saúde", d, 100_00) for d in days], date(2026, 10, 20))
    assert s.next_expected == date(2026, 11, 15)


def test_usual_day_across_the_month_end() -> None:
    assert rec.usual_day([date(2026, 8, 31), date(2026, 10, 1), date(2026, 11, 1)]) == 1
    assert rec.usual_day([date(2026, 9, 1), date(2026, 9, 30), date(2026, 10, 31)]) == 31
    assert rec.usual_day([date(2026, 9, 1), date(2026, 10, 12), date(2026, 11, 20)]) is None


def test_empty_account_waits_for_the_next_income(conn: sqlite3.Connection) -> None:
    [c] = tools(date(2026, 12, 22)).pj_withdrawal()["companies"]
    assert c["available_now"]["cents"] == 0
    assert [(e["date"], e["amount"]["cents"]) for e in c["expected_income"]] == [
        ("2027-01-04", 10000_00)
    ]
    to_pay = {e["kind"]: (e["date"], e["amount"]["cents"]) for e in c["to_pay"]}
    assert to_pay == {
        "outras contas": ("2027-01-10", 300_00),
        "impostos": ("2027-01-15", 1200_00),  # 10% of December's income
    }
    assert c["until"] == "2027-01-15"
    assert c["available_later"]["cents"] == 10000_00 - 1200_00 - 300_00
    assert c["withdrawn_this_month"]["cents"] == 3000_00
    assert c["pro_labore_reference"]["income_month"] == "2026-11"
    assert c["pro_labore_reference"]["reference"]["cents"] == 2800_00
    assert "a partir de 04/01" in c["summary"]


def test_money_for_the_month_taxes_is_held_back(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM transactions WHERE posted_date > '2026-12-08'")
    balance(conn, 9000_00)
    [c] = tools(date(2026, 12, 8)).pj_withdrawal()["companies"]
    assert c["available_now"]["cents"] == 9000_00 - 1000_00 - 300_00


def test_second_payment_of_the_month_is_still_expected(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM transactions WHERE description_raw = 'FISCO SINTETICO' "
        "AND posted_date = '2026-12-15' AND amount_cents = -40000"
    )
    balance(conn, 2000_00)
    [c] = tools(date(2026, 12, 15)).pj_withdrawal()["companies"]
    assert c["available_now"]["cents"] == 2000_00 - 400_00


def test_after_the_taxes_the_rest_is_free_and_the_reserve_stays(conn: sqlite3.Connection) -> None:
    balance(conn, 2000_00)
    [c] = tools(date(2026, 12, 16)).pj_withdrawal()["companies"]
    assert c["available_now"]["cents"] == 2000_00
    tools(date(2026, 12, 16)).set_pj_partner("Empresa PJ", "Pessoa PF", 1500)
    [c] = tools(date(2026, 12, 16)).pj_withdrawal()["companies"]
    assert (c["reserve"]["cents"], c["available_now"]["cents"]) == (1500_00, 500_00)


def test_without_recurring_income_next_month_is_held_back(conn: sqlite3.Connection) -> None:
    conn.execute(
        "UPDATE transactions SET posted_date = '2026-12-20' "
        "WHERE posted_date = '2026-12-01' AND amount_cents > 0"
    )
    conn.execute("DELETE FROM transactions WHERE posted_date BETWEEN '2026-10-01' AND '2026-10-04'")
    balance(conn, 5000_00)
    [c] = tools(date(2026, 12, 22)).pj_withdrawal()["companies"]
    assert c["expected_income"] == []
    assert c["available_now"]["cents"] < 5000_00 - 1200_00 + 1
    assert c["available_later"]["cents"] == 0


def test_fixed_payee_uses_the_last_amount() -> None:
    fee = [Charge("contador", "CONTADOR", "Impostos e taxas", date(2026, m, 5), 200_00 + m)
           for m in (8, 9, 10, 12)]  # fmt: skip
    income = [Charge("c", "C", "Receitas", date(2026, m, 1), m * 1000_00) for m in range(7, 13)]
    flows = company.Flows(income, fee, [], [])
    [due] = company.taxes(flows, date(2026, 12, 22), date(2027, 1, 31), {})
    assert (due.when, due.cents) == (date(2027, 1, 5), 200_12)


def test_occasional_tax_is_not_expected() -> None:
    paid = [Charge("multa", "MULTA", "Impostos e taxas", date(2026, m, 5), 200_00) for m in (9, 11)]
    flows = company.Flows([], paid, [], [])
    assert company.taxes(flows, date(2026, 12, 22), date(2027, 1, 31), {}) == []


def test_forecast_shows_company_costs_and_possible_income(conn: sqlite3.Connection) -> None:
    balance(conn, 2000_00)
    out = tools(date(2026, 12, 22)).cash_forecast(until="2027-01-20")
    people = {f["person"]: f for f in out["forecasts"]}
    assert people["Empresa PJ"]["possible_income"] == []
    assert {e["kind"] for e in people["Empresa PJ"]["company_costs"]} == {
        "impostos",
        "outras contas",
    }
    pf = people["Pessoa PF"]
    assert pf["possible_income"] == [
        {"company": "Empresa PJ", "available_now": {"cents": 2000_00, "brl": "R$ 2.000,00"}}
    ]
    assert pf["with_income"]["end"]["cents"] == 1000_00 + 3000_00  # not added


def test_no_new_digest_alert(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM transactions WHERE posted_date > '2026-12-08'")
    conn.commit()
    assert tools(date(2026, 12, 8)).weekly_digest()["cash_alerts"] == []


def test_no_balance_and_no_company(conn: sqlite3.Connection) -> None:
    balance(conn, None)
    [c] = tools(date(2026, 12, 22)).pj_withdrawal()["companies"]
    assert c["available_now"] is None and "sem saldo" in c["summary"]
    tools(date(2026, 12, 22)).set_pj_partner("pj", "-")
    out = tools(date(2026, 12, 22)).pj_withdrawal()
    assert out["companies"] == [] and "Nenhuma empresa" in out["summary"]


def test_link_errors(conn: sqlite3.Connection) -> None:
    t = tools(date(2026, 12, 22))
    for args in (("pj", "pj"), ("nada", "pf"), ("pf", "pj"), ("pj", "pf", -1.0)):
        with pytest.raises(ToolError):
            t.set_pj_partner(*args)


def test_cli(conn: sqlite3.Connection) -> None:
    runner = CliRunner()
    out = runner.invoke(app, ["pj", "link", "pj", "pf", "--reserva", "500"])
    assert out.exit_code == 0 and "reserva de R$ 500,00" in out.output
    assert runner.invoke(app, ["pj", "link", "pj", "ninguem"]).exit_code == 1
    out = runner.invoke(app, ["pj", "available"])
    assert out.exit_code == 0 and "Empresa PJ" in out.output
