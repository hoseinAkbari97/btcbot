from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "docs" / "research" / "stage3aj" / "stage3aj_preregistration.json"
COST_DOC = ROOT / "docs" / "STAGE3AJ_COST_FEASIBILITY.md"
SPEC_DOC = ROOT / "docs" / "STAGE3AJ_STRATEGY_PREREGISTRATION.md"


def _load() -> dict:
    assert SPEC_PATH.exists(), f"missing spec: {SPEC_PATH}"
    return json.loads(SPEC_PATH.read_text())


def test_stage3aj_spec_exists_and_is_frozen() -> None:
    spec = _load()
    assert spec["stage"] == "3AJ"
    assert spec["status"] == "frozen_pre_registration"
    gov = spec["governance"]
    assert gov["mode"] == "DEMO_only"
    assert gov["live_trading"] == "disabled"
    assert gov["leverage"] is False
    assert gov["futures"] is False
    assert gov["shorting"] is False
    assert gov["ml_ai_ga_or_automated_search"] is False
    assert gov["modify_existing_strategies"] is False
    assert gov["parameter_optimization"] is False
    assert gov["candidate_implemented"] is False
    assert gov["candidate_registered_in_production"] is False
    assert gov["test_period_used_for_selection"] is False
    assert gov["family_size"] == 1


def test_stage3aj_data_policy() -> None:
    spec = _load()
    data = spec["data"]
    assert data["symbol"] == "BTCUSDT"
    assert data["timeframe"] == "4h"
    assert data["source_file_sha256"] == (
        "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa"
    )
    assert data["bars"] == 12414
    assert data["missing_bars"] == 0
    assert data["gaps"] == 0
    assert data["duplicates"] == 0
    assert data["invalid_ohlc"] == 0
    assert data["first_open"] == "2021-01-01T00:00:00Z"
    assert data["last_open"] == "2026-08-31T20:00:00Z"
    assert data["unchanged_files"] is True
    splits = spec["splits"]
    q = splits["quarantine"]
    assert q["start"] == "2024-01-01T00:00:00Z"
    assert q["end_exclusive"] == "2024-07-01T00:00:00Z"
    test = splits["test"]
    assert test["start"] == "2024-07-01T00:00:00Z"
    assert test["end_exclusive"] == "2026-09-01T00:00:00Z"
    assert test["untouched"] is True
    assert test["never_used_by_stage_3ah_or_3ai"] is True


def test_stage3aj_cost_gate_is_conservative_and_justified() -> None:
    spec = _load()
    gate = spec["gate"]
    primary = spec["cost_model"]["primary_scenarios_usdt"]
    assert primary["optimistic"]["round_trip_bp"] == 34
    assert primary["base"]["round_trip_bp"] == 50
    assert primary["conservative"]["round_trip_bp"] == 96
    # hard floor is the conservative all-in cost, not an arbitrary number
    assert gate["hard_gross_edge_bp_per_round_trip"] == primary["conservative"]["round_trip_bp"]
    # statistical floor must clear base cost
    assert gate["statistical_gross_edge_floor_bp_per_round_trip"] == primary["base"][
        "round_trip_bp"
    ]
    # margin equals the unmeasured base->conservative uncertainty gap
    assert gate["cost_uncertainty_margin_bp"] == 46
    assert gate["min_test_round_trips"] >= 15
    assert gate["max_drawdown"] == 0.4
    assert gate["max_portfolio_exposure"] == 0.5
    assert gate["max_risk_per_trade"] == 0.01
    assert gate["max_open_positions"] == 1


def test_stage3aj_candidate_is_single_frozen_rule() -> None:
    spec = _load()
    c = spec["candidate"]
    assert c["id"] == "btcusdt_4h_donchian_55_20_trend_v1"
    assert c["version"] == "1.0.0"
    assert c["market"] == "BTCUSDT"
    assert c["timeframe"] == "4h"
    assert c["direction"] == "long_only_spot"
    assert c["one_position_only"] is True
    assert c["pyramiding"] is False
    assert c["leverage"] == 1
    assert c["shorting"] is False
    assert c["target"] is None
    assert c["time_exit"] is None
    assert c["search_space"] == {}
    assert c["trials"] == 1
    p = c["parameters"]
    assert p["entry_lookback_bars"] == 55
    assert p["exit_lookback_bars"] == 20
    assert p["atr_period_bars"] == 20
    assert p["stop_atr_multiple"] == 2.0
    assert p["risk_fraction"] == 0.01
    assert p["max_portfolio_exposure"] == 0.5
    assert p["max_open_positions"] == 1
    assert p["fill_latency_bars"] == 1
    assert "take_profit" not in str(p).lower()
    assert c["entry"]["no_same_bar_reentry"] is True
    assert c["exit"]["no_take_profit"] is True
    assert c["exit"]["no_time_exit"] is True


def test_stage3aj_docs_exist_and_reference_key_constraints() -> None:
    assert COST_DOC.exists()
    assert SPEC_DOC.exists()
    cost = COST_DOC.read_text().lower()
    spec_doc = SPEC_DOC.read_text().lower()
    for needle in ["96 bp", "50 bp", "btcirt", "btcusdt", "inconclusive"]:
        assert needle in cost
    for needle in [
        "frozen",
        "exactly one",
        "quarantine",
        "2024-07-01",
        "no take-profit",
        "long-only",
        "not implemented",
    ]:
        assert needle in spec_doc


def test_stage3aj_evaluation_has_required_sections() -> None:
    spec = _load()
    ev = spec["evaluation"]
    gate = spec["gate"]
    for key in [
        "metrics",
        "statistical_inference",
        "cost_sensitivity",
        "reporting",
        "regimes",
        "benchmarks",
    ]:
        assert key in ev
    for key in ["acceptance_criteria", "falsification_criteria", "inconclusive_conditions"]:
        assert key in gate
    assert len(gate["acceptance_criteria"]) >= 10
    assert len(gate["falsification_criteria"]) >= 8
    assert len(gate["inconclusive_conditions"]) >= 3
    assert "exposure_matched_buy_and_hold" in gate["benchmarks"]
    si = ev["statistical_inference"]
    assert "block bootstrap" in si["primary"].lower()
    assert "not an i.i.d" in si["serial_correlation"].lower()
