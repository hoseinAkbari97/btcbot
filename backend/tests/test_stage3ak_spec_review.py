from __future__ import annotations

import hashlib
import json
from datetime import UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "backend" / "data" / "datasets" / "BTCUSDT-4h-20210101-20260901.json"
SPEC = ROOT / "docs" / "research" / "stage3aj" / "stage3aj_preregistration.json"
REVIEW = ROOT / "docs" / "STAGE3AK_INDEPENDENT_SPEC_REVIEW.md"
READINESS = ROOT / "docs" / "STAGE3AK_IMPLEMENTATION_READINESS.md"
SUMMARY = ROOT / "docs" / "STAGE3AK_AUDIT_SUMMARY.md"


def test_stage3ak_docs_exist() -> None:
    assert REVIEW.exists()
    assert READINESS.exists()
    assert SUMMARY.exists()
    review = REVIEW.read_text().lower()
    readiness = READINESS.read_text().lower()
    summary = SUMMARY.read_text().lower()
    for needle in [
        "conditional pass",
        "no implementation",
        "test untouched",
        "effective risk",
    ]:
        assert needle in review
    for needle in ["isolated implementation", "no test-period performance evaluation", "readiness"]:
        assert needle in readiness
    for needle in ["pass with conditions", "data integrity", "conditional pass"]:
        assert needle in summary


def test_stage3aj_spec_unchanged_core_fields() -> None:
    spec = json.loads(SPEC.read_text())
    assert spec["stage"] == "3AJ"
    assert spec["status"] == "frozen_pre_registration"
    assert spec["candidate"]["id"] == "btcusdt_4h_donchian_55_20_trend_v1"
    assert spec["gate"]["hard_gross_edge_bp_per_round_trip"] == 96
    assert spec["gate"]["statistical_gross_edge_floor_bp_per_round_trip"] == 50
    assert spec["splits"]["quarantine"]["start"] == "2024-01-01T00:00:00Z"
    assert spec["splits"]["test"]["start"] == "2024-07-01T00:00:00Z"


def test_dataset_hash_and_split_contract() -> None:
    raw = DATASET.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    assert sha == "35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa"

    candles = json.loads(raw)
    assert len(candles) == 12414
    # quick boundary checks (no performance stats)
    first = candles[0]["open_time"]
    last = candles[-1]["open_time"]
    assert str(first).startswith("2021-01-01")
    assert str(last).startswith("2026-08-31")

    # split counts by timestamp prefix/year-month ranges
    from datetime import datetime

    def parse(v: object) -> datetime:
        if isinstance(v, int | float):
            return datetime.fromtimestamp(v / 1000 if v > 10**12 else v, tz=UTC)
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))

    rows = [parse(c["open_time"]) for c in candles]
    assert rows[0] == datetime(2021, 1, 1, tzinfo=UTC)
    assert rows[-1] == datetime(2026, 8, 31, 20, tzinfo=UTC)
    assert len(rows) == len(set(rows))

    def n(start: str, end: str) -> int:
        s = datetime.fromisoformat(start.replace("Z", "+00:00"))
        e = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return sum(1 for t in rows if s <= t < e)

    assert n("2021-01-01T00:00:00Z", "2023-01-01T00:00:00Z") == 4380
    assert n("2023-01-01T00:00:00Z", "2024-01-01T00:00:00Z") == 2190
    assert n("2024-01-01T00:00:00Z", "2024-07-01T00:00:00Z") == 1092
    assert n("2024-07-01T00:00:00Z", "2026-09-01T00:00:00Z") == 4752
