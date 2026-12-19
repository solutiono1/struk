from __future__ import annotations

import json
import shutil
from pathlib import Path

from struk.settings import ROOT, get_settings
from struk.tools import retail


def test_known_model_has_default_price_estimates(monkeypatch) -> None:
    monkeypatch.delenv("STRUK_INPUT_USD_PER_MTOK", raising=False)
    monkeypatch.delenv("STRUK_OUTPUT_USD_PER_MTOK", raising=False)
    monkeypatch.setenv("STRUK_MODEL", "gemini-3.1-flash-lite-preview")
    settings = get_settings()
    assert settings.input_usd_per_mtok == 0.25
    assert settings.output_usd_per_mtok == 1.5


def test_explicit_price_env_overrides_defaults(monkeypatch) -> None:
    monkeypatch.setenv("STRUK_MODEL", "gemini-3.1-flash-lite-preview")
    monkeypatch.setenv("STRUK_INPUT_USD_PER_MTOK", "1.25")
    monkeypatch.setenv("STRUK_OUTPUT_USD_PER_MTOK", "2.5")
    settings = get_settings()
    assert settings.input_usd_per_mtok == 1.25
    assert settings.output_usd_per_mtok == 2.5


def test_fixtures_dir_override_is_labelled(tmp_path: Path, monkeypatch) -> None:
    source = ROOT / "tenants" / "fixtures"
    for name in ("retail_orders.json", "return_policy.json"):
        shutil.copy(source / name, tmp_path / name)
    orders = json.loads((tmp_path / "retail_orders.json").read_text(encoding="utf-8"))
    first_order = sorted(orders["orders"])[0]
    monkeypatch.setenv("STRUK_FIXTURES_DIR", str(tmp_path))
    result = retail.lookup_order(first_order)
    assert result["found"] is True
    assert result["source"] == "local_fixture"
