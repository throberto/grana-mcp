from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from grana_mcp import cli, config
from grana_mcp.providers import b3
from grana_mcp.store import db
from tests.xlsx import Cell, write_xlsx

AS_OF = date(2026, 12, 4)

ACOES: list[list[Cell]] = [
    ["Posição em ações - dados sintéticos"],
    [],
    ["Produto", "Instituição", "Conta", "Código de Negociação", "Tipo", "Quantidade",
     "Preço de Fechamento", "Valor Atualizado"],
    ["SINT3 - EMPRESA SINTETICA S.A.", "XP INVESTIMENTOS CCTVM S/A", "123", "SINT3", "ON",
     100, 12.34, 1234],
    ["Total", None, None, None, None, None, None, 1234],
]  # fmt: skip
TESOURO: list[list[Cell]] = [
    ["Produto", "Instituição", "Indexador", "Vencimento", "Quantidade", "Valor Aplicado",
     "Valor bruto", "Valor líquido", "Valor Atualizado"],
    ["Tesouro IPCA+ 2035", "XP INVESTIMENTOS CCTVM S/A", "IPCA", "15/05/2035", 1.5,
     "3.000,00", 4000.0, 3900.5, 4000.0],
    ["Tesouro Selic 2029", "XP INVESTIMENTOS CCTVM S/A", "SELIC", 47178, 0.1, "-", None,
     None, 1650.75],
]  # fmt: skip
RENDA_FIXA: list[list[Cell]] = [
    ["Produto", "Instituição", "Emissor", "Código", "Indexador", "Vencimento", "Quantidade",
     "Valor Atualizado CURVA"],
    ["CDB - BANCO SINTETICO", "XP INVESTIMENTOS CCTVM S/A", "BANCO SINTETICO", "CDB1",
     "DI", "01/02/2028", 1, 1000],
    ["CDB - BANCO SINTETICO", "XP INVESTIMENTOS CCTVM S/A", "BANCO SINTETICO", "CDB1",
     "DI", "01/02/2028", 1, 1000],
]  # fmt: skip


def sample(tmp_path: Path) -> Path:
    return write_xlsx(
        tmp_path / "posicao.xlsx",
        {
            "Acoes": ACOES,
            "Tesouro Direto": TESOURO,
            "Renda Fixa": RENDA_FIXA,
            "Resumo": [["Nada aqui"], ["sem cabeçalho"]],
        },
    )


def test_parse_position(tmp_path: Path) -> None:
    pos = b3.parse_position(sample(tmp_path), AS_OF)
    assert pos.sheets_read == ["Acoes", "Tesouro Direto", "Renda Fixa"]
    assert pos.sheets_skipped == ["Resumo"]
    by_name = {i.name: i for i in pos.investments}
    assert len(pos.investments) == 5  # the Total row is skipped; duplicates are kept
    stock = by_name["SINT3 - EMPRESA SINTETICA S.A."]
    assert (stock.type, stock.subtype, stock.code) == ("EQUITY", "STOCK", "SINT3")
    assert stock.gross_cents == 123400 and stock.quantity == 100
    assert stock.institution == "XP INVESTIMENTOS CCTVM S/A" and stock.as_of == AS_OF
    ipca = by_name["Tesouro IPCA+ 2035"]
    assert (ipca.type, ipca.subtype, ipca.rate_type) == ("FIXED_INCOME", "TREASURY", "IPCA")
    assert (ipca.gross_cents, ipca.net_cents, ipca.invested_cents) == (400000, 390050, 300000)
    assert ipca.due_date == date(2035, 5, 15)
    selic = by_name["Tesouro Selic 2029"]
    assert selic.due_date == date(2029, 3, 1)  # Excel serial date
    assert selic.invested_cents is None and selic.gross_cents == 165075
    cdbs = [i for i in pos.investments if i.code == "CDB1"]
    assert len({c.id for c in cdbs}) == 2 and all(c.gross_cents == 100000 for c in cdbs)
    assert all(c.issuer == "BANCO SINTETICO" for c in cdbs) and ipca.issuer is None


def test_ids_are_stable_between_imports(tmp_path: Path) -> None:
    a = {i.id for i in b3.parse_position(sample(tmp_path), AS_OF).investments}
    b = {i.id for i in b3.parse_position(sample(tmp_path), date(2027, 1, 1)).investments}
    assert a == b


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1.234,56", "1234.56"), ("1234.56", "1234.56"), ("R$ 10,00", "10.00"), ("-", None),
     ("", None), ("abc", None)],
)  # fmt: skip
def test_parse_number(text: str, expected: str | None) -> None:
    got = b3.parse_number(text)
    assert (str(got) if got is not None else None) == expected


def test_not_xlsx_and_empty(tmp_path: Path) -> None:
    bad = tmp_path / "x.xlsx"
    bad.write_text("not a zip")
    with pytest.raises(b3.B3FormatError):
        b3.parse_position(bad, AS_OF)
    empty = write_xlsx(tmp_path / "e.xlsx", {"Resumo": [["nada"]]})
    with pytest.raises(b3.B3FormatError, match="no positions"):
        b3.parse_position(empty, AS_OF)


def test_dtd_is_refused(tmp_path: Path) -> None:
    path = sample(tmp_path)
    evil = tmp_path / "evil.xlsx"
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(evil, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/workbook.xml":
                data = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + data[38:]
            dst.writestr(name, data)
    with pytest.raises(b3.B3FormatError, match="DTD"):
        b3.parse_position(evil, AS_OF)


def test_cli_import_b3_replaces_previous(tmp_path: Path) -> None:
    runner = CliRunner()
    path = sample(tmp_path)
    out = runner.invoke(
        cli.app, ["import-b3", str(path), "--profile", "Ana", "--date", "2026-12-04"]
    )
    assert out.exit_code == 0, out.output
    assert "5 posição(ões)" in out.output and "Abas ignoradas: Resumo" in out.output
    small = write_xlsx(tmp_path / "p2.xlsx", {"Acoes": ACOES})
    assert runner.invoke(cli.app, ["import-b3", str(small), "--profile", "ana"]).exit_code == 0
    conn = db.connect(config.db_path())
    rows = conn.execute("SELECT profile_id, source, item_id FROM investments").fetchall()
    assert [tuple(r) for r in rows] == [("ana", "b3", None)]
    bad = runner.invoke(cli.app, ["import-b3", str(path), "--profile", "ana", "--date", "x"])
    assert bad.exit_code == 1
