from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIG = ROOT / "docs/research/stage3aj/stage3aj_preregistration.json"
AMEND_MD = ROOT / "docs/research/stage3aj/STAGE3AJ_AMENDMENT_v1.0.1.md"
AMEND_JSON = ROOT / "docs/research/stage3aj/stage3aj_preregistration_v1_0_1_amendment.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text())


def test_original_v100_spec_preserved() -> None:
    orig = _load(ORIG)
    assert orig["version"] == "1.0.0"
    assert orig["status"] == "frozen_pre_registration"
    assert orig["candidate"]["parameters"] == {
        "entry_lookback_bars": 55,
        "exit_lookback_bars": 20,
        "atr_period_bars": 20,
        "stop_atr_multiple": 2.0,
        "risk_fraction": 0.01,
        "max_portfolio_exposure": 0.5,
        "max_open_positions": 1,
        "fill_latency_bars": 1,
    }
    assert orig["splits"]["test"]["start"] == "2024-07-01T00:00:00Z"
    assert orig["splits"]["quarantine"]["start"] == "2024-01-01T00:00:00Z"
    assert orig["gate"]["hard_gross_edge_bp_per_round_trip"] == 96
    assert orig["gate"]["statistical_gross_edge_floor_bp_per_round_trip"] == 50


def test_v101_amendment_preserves_economics() -> None:
    orig = _load(ORIG)
    amended = _load(AMEND_JSON)
    assert amended["version"] == "1.0.1"
    assert amended["amends"]["version"] == "1.0.0"
    assert amended["amends"]["economic_parameters_changed"] is False
    assert amended["candidate"]["parameters"] == orig["candidate"]["parameters"]
    assert amended["gate"] == orig["gate"]
    assert amended["splits"] == orig["splits"]
    assert amended["cost_model"] == orig["cost_model"]
    assert amended["candidate"]["id"] == orig["candidate"]["id"]


def test_v101_clarifications_present() -> None:
    amended = _load(AMEND_JSON)
    sizing = amended["candidate"]["sizing"]
    exit_ = amended["candidate"]["exit"]
    ex = amended["candidate"]["execution_assumptions"]
    assert sizing["target_risk_fraction"] == 0.01
    assert "effective risk may be lower" in sizing["effective_risk_note"].lower()
    assert "entry_fill_price - stop_distance_price" in sizing["initial_stop_price"]
    assert "available_cash_minus_entry_fee_reserve" in sizing["notional_cap"]
    assert "precedence" in exit_
    assert "intrabar" in exit_["precedence"].lower()
    assert ex["closed_bars_only"] is True
    assert ex["cost_components_additive"] is True
    assert ex["min_notional_status"] == "unverified_placeholder"


def test_v101_amendment_doc_covers_required_points() -> None:
    text = AMEND_MD.read_text().lower()
    for needle in [
        "effective risk",
        "stop_distance_price = 2",
        "initial_stop_price = entry_fill_price - stop_distance_price",
        "intrabar stop evaluation",
        "precedence",
        "additive",
        "96 bp",
        "completed 4h candles",
        "fee-aware",
        "unverified",
        "no economic parameters change",
    ]:
        assert needle in text
