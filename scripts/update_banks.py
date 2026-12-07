"""Regenerate src/grana_mcp/rules/banks_br.json (COMPE code -> friendly name).

Source: BancosBrasileiros (https://github.com/guibranco/BancosBrasileiros, public
domain / Unlicense), which consolidates the Banco Central list of STR participants.
Formal names are shortened ("BCO C6 S.A." -> "C6 Bank"); FRIENDLY overrides the
best-known ones. The server never downloads anything: run this by hand and commit.

Usage: uv run python scripts/update_banks.py [bancos.json]
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/guibranco/BancosBrasileiros/main/data/bancos.json"
OUT = Path(__file__).resolve().parent.parent / "src/grana_mcp/rules/banks_br.json"

FRIENDLY = {
    "001": "Banco do Brasil",
    "033": "Santander",
    "041": "Banrisul",
    "070": "BRB",
    "077": "Inter",
    "102": "XP Investimentos",
    "104": "Caixa",
    "197": "Stone",
    "208": "BTG Pactual",
    "212": "Banco Original",
    "237": "Bradesco",
    "260": "Nubank",
    "290": "PagBank",
    "323": "Mercado Pago",
    "336": "C6 Bank",
    "341": "Itaú",
    "348": "Banco XP",
    "380": "PicPay",
    "403": "Cora",
    "422": "Safra",
    "623": "Banco Pan",
    "655": "Banco Votorantim",
    "748": "Sicredi",
    "756": "Sicoob",
}

# Legal suffixes and type markers dropped from the end of a name.
SUFFIX = re.compile(
    r"[\s,.-]*\b(S\.?\s?/?A\.?|LTDA\.?|EIRELI|ME|EPP|IP|SCFI|SCD|SCMEPP|DTVM|CTVM|CCTVM|"
    r"CFI|C\.F\.I\.?|CVM|SEP|CC|C\.?C\.?|COOP)\s*$",
    re.IGNORECASE,
)
SMALL = {"de", "do", "da", "dos", "das", "e", "em", "no", "na", "nos", "nas", "la"}


def friendly(short: str) -> str:
    name = re.sub(r"\bBCO\b\.?", "Banco", short.strip().strip('"'))
    name = name.split(" - ", 1)[0]  # drops "- em Liquidação Extrajudicial" and the like
    name = re.sub(r"\bS\s?[./]\s?A\b\.?|\bLTDA\b\.?|\b(?:C?C?T?)?DTVM\b", " ", name, flags=re.I)
    name = re.sub(r"\s+", " ", name)
    previous = None
    while previous != name:
        previous = name
        name = SUFFIX.sub("", name).strip(" ,.-")
    words = []
    for i, w in enumerate(name.split(" ")):
        lower = w.lower()
        if i and lower in SMALL:
            words.append(lower)
        elif len(w) <= 3 and w.isupper() and lower not in {"bco"}:
            words.append(w)  # acronyms: BRB, BTG, XP
        else:
            lead = len(w) - len(w.lstrip("("))
            words.append(w[:lead] + w[lead : lead + 1].upper() + w[lead + 1 :].lower())
    return " ".join(words) or short.strip()


def build(entries: list[dict[str, object]]) -> dict[str, str]:
    banks: dict[str, str] = {}
    for e in entries:
        code = str(e.get("COMPE") or "").strip()
        short = str(e.get("ShortName") or e.get("LongName") or "").strip()
        if code.isdigit() and short:
            banks[code.zfill(3)] = FRIENDLY.get(code.zfill(3)) or friendly(short)
    banks.update({k: v for k, v in FRIENDLY.items() if k not in banks})
    return dict(sorted(banks.items()))


def main() -> None:
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1]).read_bytes()
    else:
        with urllib.request.urlopen(SOURCE, timeout=30) as resp:
            raw = resp.read()
    banks = build(json.loads(raw.decode("utf-8-sig")))
    OUT.write_text(json.dumps(banks, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(banks)} instituições em {OUT}")


if __name__ == "__main__":
    main()
