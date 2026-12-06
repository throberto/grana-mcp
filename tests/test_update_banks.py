from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "update_banks.py"
spec = importlib.util.spec_from_file_location("update_banks", SCRIPT)
assert spec and spec.loader
update_banks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update_banks)


def test_friendly_names() -> None:
    f = update_banks.friendly
    assert f("BCO DO NORDESTE DO BRASIL S.A.") == "Banco do Nordeste do Brasil"
    assert f("MIRAE ASSET (BRASIL) CCTVM LTDA.") == "Mirae Asset (Brasil)"
    assert f("BANCO LETSBANK S.A. - EM LIQUIDAÇÃO EXTRAJUDICIAL") == "Banco Letsbank"
    assert f("BRB - BCO DE BRASILIA S.A.") == "BRB"


def test_build_prefers_overrides_and_pads_codes() -> None:
    out = update_banks.build(
        [
            {"COMPE": "336", "ShortName": "BCO C6 S.A."},
            {"COMPE": "4", "ShortName": "BCO DO NORDESTE DO BRASIL S.A."},
            {"COMPE": None, "ShortName": "SEM CODIGO"},
        ]
    )
    assert out["336"] == "C6 Bank"
    assert out["004"] == "Banco do Nordeste do Brasil"
    assert "260" in out  # overrides fill codes missing from the source
