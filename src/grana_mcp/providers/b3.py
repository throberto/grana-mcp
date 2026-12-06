"""Import of the position spreadsheet from B3's Área do Investidor (offline).

The investor downloads it at investidor.b3.com.br (Extratos -> Posição ->
Baixar Excel). It has one sheet per product group (Ações, BDR, ETF, Fundo de
Investimento, Renda Fixa, Tesouro Direto...), each with a header row and a
"Total" row at the end. Columns are found by name, not position, because B3
changes them over time; a sheet without a recognizable header is skipped.

The .xlsx is read with the standard library only (zip + XML), so this module
adds no dependency and never touches the network.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

from grana_mcp.money import to_cents
from grana_mcp.providers.base import Investment

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
MAX_MEMBER_BYTES = 50 * 1024 * 1024  # a real export is well under 1 MB
HEADER_SCAN_ROWS = 30

# sheet name (normalized) -> (Pluggy-style type, subtype)
SHEET_TYPES: dict[str, tuple[str, str | None]] = {
    "acoes": ("EQUITY", "STOCK"),
    "bdr": ("EQUITY", "BDR"),
    "etf": ("ETF", "ETF"),
    "fundo de investimento": ("MUTUAL_FUND", None),
    "renda fixa": ("FIXED_INCOME", None),
    "tesouro direto": ("FIXED_INCOME", "TREASURY"),
}

# field -> accepted header names (normalized), best first
COLUMNS: dict[str, tuple[str, ...]] = {
    "name": ("produto",),
    "code": ("codigo de negociacao", "codigo"),
    "institution": ("instituicao",),
    "quantity": ("quantidade",),
    "gross": ("valor atualizado", "valor atualizado curva", "valor atualizado mtm", "valor bruto"),
    "net": ("valor liquido",),
    "invested": ("valor aplicado",),
    "rate_type": ("indexador",),
    "due": ("vencimento",),
    "issuer": ("emissor",),
}


class B3FormatError(ValueError):
    """The file is not a readable B3 position spreadsheet."""


@dataclass(frozen=True, slots=True)
class Position:
    investments: list[Investment]
    sheets_read: list[str]
    sheets_skipped: list[str]


def norm(text: str) -> str:
    """Lowercase, no accents, single spaces: 'Código de  Negociação' -> 'codigo de negociacao'."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().lower()


def parse_number(value: str | None) -> Decimal | None:
    """'1.234,56', '1234.56', '-', '' -> Decimal or None. xlsx numbers arrive as '1234.56'."""
    if value is None:
        return None
    v = value.strip().replace("R$", "").replace("\xa0", "").strip()
    if v in ("", "-", "--"):
        return None
    if "," in v:  # Brazilian text format
        v = v.replace(".", "").replace(",", ".")
    try:
        return Decimal(v)
    except InvalidOperation:
        return None


def parse_date(value: str | None) -> date | None:
    """'31/12/2029', '2029-12-31' or an Excel serial ('47483') -> date."""
    if not value or not value.strip() or value.strip() == "-":
        return None
    v = value.strip()
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", v)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2}).*", v)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    serial = parse_number(v)
    if serial is not None and 1 <= serial < 100_000:
        return date(1899, 12, 30) + timedelta(days=int(serial))
    return None


def _read(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > MAX_MEMBER_BYTES:
        raise B3FormatError(f"{name} is too large")
    return zf.read(name)


def _xml(zf: zipfile.ZipFile, name: str) -> ET.Element:
    """Parse one part. Spreadsheet XML never needs a DTD, so any DOCTYPE/ENTITY is
    refused up front: with no entities, entity-expansion attacks cannot happen, and
    expat never fetches external resources."""
    data = _read(zf, name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise B3FormatError(f"{name} has a DTD; refusing")
    return ET.fromstring(data)  # noqa: S314 - DTDs refused above


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref)
    if not letters:
        return 0
    n = 0
    for ch in letters.group(0):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    """Sheet name -> rows of cell text (numbers as written in the XML)."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise B3FormatError("not an .xlsx file") from exc
    with zf:
        names = set(zf.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = _xml(zf, "xl/sharedStrings.xml")
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        try:
            wb = _xml(zf, "xl/workbook.xml")
            rels = _xml(zf, "xl/_rels/workbook.xml.rels")
        except KeyError as exc:
            raise B3FormatError("workbook parts missing") from exc
        targets = {r.get("Id"): r.get("Target", "") for r in rels.iter(PKG_REL)}
        out: dict[str, list[list[str]]] = {}
        for sheet in wb.iterfind("m:sheets/m:sheet", NS):
            target = targets.get(sheet.get(REL_NS), "").lstrip("/")
            part = target if target.startswith("xl/") else f"xl/{target}"
            if part not in names:
                continue
            root = _xml(zf, part)
            rows: list[list[str]] = []
            for row in root.iterfind("m:sheetData/m:row", NS):
                cells: dict[int, str] = {}
                for c in row.iterfind("m:c", NS):
                    kind = c.get("t")
                    if kind == "inlineStr":
                        text = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
                    else:
                        v = c.find("m:v", NS)
                        text = v.text or "" if v is not None else ""
                        if kind == "s" and text.isdigit() and int(text) < len(shared):
                            text = shared[int(text)]
                    cells[_col_index(c.get("r", "A1"))] = text
                if cells:
                    width = max(cells) + 1
                    rows.append([cells.get(i, "") for i in range(width)])
                else:
                    rows.append([])
            out[sheet.get("name", "")] = rows
        return out


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    for i, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        names = [norm(c) for c in row]
        if "produto" not in names:
            continue
        cols: dict[str, int] = {}
        for field, accepted in COLUMNS.items():
            for a in accepted:
                if a in names:
                    cols[field] = names.index(a)
                    break
        if "gross" in cols or "quantity" in cols:
            return i, cols
    return None


def _id(sheet: str, *parts: str | None) -> str:
    key = "|".join([norm(sheet), *[norm(p or "") for p in parts]])
    return "b3:" + hashlib.sha256(key.encode()).hexdigest()[:24]


def parse_position(path: Path, as_of: date) -> Position:
    sheets = read_xlsx(path)
    investments: list[Investment] = []
    seen_ids: set[str] = set()
    read: list[str] = []
    skipped: list[str] = []
    for sheet_name, rows in sheets.items():
        found = _header(rows)
        if found is None:
            skipped.append(sheet_name)
            continue
        start, cols = found
        type_, subtype = SHEET_TYPES.get(norm(sheet_name), ("OTHER", None))

        def cell(row: list[str], field: str, cols: dict[str, int] = cols) -> str | None:
            i = cols.get(field)
            return row[i].strip() if i is not None and i < len(row) and row[i].strip() else None

        n_before = len(investments)
        for row in rows[start + 1 :]:
            name = cell(row, "name")
            if not name or norm(name).startswith("total"):
                continue
            code, inst, due = cell(row, "code"), cell(row, "institution"), cell(row, "due")
            gross = parse_number(cell(row, "gross"))
            net = parse_number(cell(row, "net"))
            invested = parse_number(cell(row, "invested"))
            qty = parse_number(cell(row, "quantity"))
            inv_id = _id(sheet_name, name, code, inst, due)
            n = 2
            while inv_id in seen_ids:  # two identical lines (e.g. same CDB bought twice)
                inv_id = _id(sheet_name, name, code, inst, due, str(n))
                n += 1
            seen_ids.add(inv_id)
            investments.append(
                Investment(
                    id=inv_id,
                    source="b3",
                    type=type_,
                    subtype=subtype,
                    name=name,
                    code=code,
                    institution=inst,
                    quantity=float(qty) if qty is not None else None,
                    gross_cents=to_cents(gross) if gross is not None else None,
                    net_cents=to_cents(net) if net is not None else None,
                    invested_cents=to_cents(invested) if invested is not None else None,
                    rate=None,
                    rate_type=cell(row, "rate_type"),
                    due_date=parse_date(due),
                    as_of=as_of,
                    issuer=cell(row, "issuer"),
                )
            )
        (read if len(investments) > n_before else skipped).append(sheet_name)
    if not investments:
        raise B3FormatError("no positions found (is this the 'Posição' export?)")
    return Position(investments, read, skipped)
