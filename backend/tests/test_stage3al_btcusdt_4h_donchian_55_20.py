from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.schemas.market_data import CandleData
from app.services.backtest.costs import BacktestCosts, apply_slippage
from app.services.backtest.stage3al.btcusdt_4h_donchian_55_20 import (
    DATASET_SHA256,
    Config,
    _atr,
    _lower,
    _upper,
    file_sha256,
    fingerprint,
    load_candles,
    run_backtest,
    summary,
)

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "backend/data/datasets/BTCUSDT-4h-20210101-20260901.json"


def _c(i: int, o: float, h: float, lo: float, cl: float, start: datetime) -> CandleData:
    ot = start + timedelta(hours=4 * i)
    return CandleData(
        symbol="BTCUSDT",
        timeframe="4h",
        open_time=ot,
        close_time=ot + timedelta(hours=4),
        open=Decimal(str(o)),
        high=Decimal(str(h)),
        low=Decimal(str(lo)),
        close=Decimal(str(cl)),
        volume=Decimal("1"),
        is_closed=True,
    )


def _flat(n: int, price: float = 100.0, start: datetime | None = None) -> list[CandleData]:
    start = start or datetime(2021, 1, 1, tzinfo=UTC)
    return [_c(i, price, price + 1, price - 1, price, start) for i in range(n)]


def _set(bar: CandleData, **kw: object) -> CandleData:
    d = bar.__dict__.copy()
    d.update(kw)
    return CandleData(**d)


def _costs(fee: str = "0", spread: str = "0", slip: str = "0") -> BacktestCosts:
    return BacktestCosts(
        fee_rate=Decimal(fee),
        spread_rate=Decimal(spread),
        slippage_rate=Decimal(slip),
        latency_bars=1,
    )


def _base_breakout() -> list[CandleData]:
    # 80 flat bars around 100. Prior 55-bar high is 101.
    candles = _flat(80, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("101"), low=Decimal("99"))
    # Make ATR20 at signal bar 55 equal to 5 (TR=5 for bars 36..55).
    # Also keep highs <=101 so upper channel remains 101.
    for i in range(36, 56):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("96"),
            close=Decimal("100"),
        )
    # Signal bar 55: close breaks above upper channel (101).
    candles[55] = _set(
        candles[55],
        open=Decimal("100"),
        high=Decimal("103"),
        low=Decimal("99"),
        close=Decimal("102"),
    )
    # Entry bar 56: open at 100, no stop hit (stop will be 100 - 2*5 = 90).
    candles[56] = _set(
        candles[56],
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("95"),
        close=Decimal("100"),
    )
    # Keep subsequent bars above lower channel (20-bar low ~96) unless test overrides.
    for i in range(57, 80):
        candles[i] = _set(candles[i], low=Decimal("95"), high=Decimal("101"), close=Decimal("100"))
    return candles


def test_channels_exclude_current_bar() -> None:
    candles = _flat(56, 100.0)
    candles.append(_c(56, 100, 200, 99, 100, candles[0].open_time))
    assert _upper(candles, 55, 55) == Decimal("101")
    assert _lower(candles, 55, 20) == Decimal("99")


def test_strict_inequality_no_trigger_on_equal() -> None:
    candles = _flat(58, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("105"))
    candles[55] = _set(candles[55], close=Decimal("105"), high=Decimal("106"), low=Decimal("99"))
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert len(res.trades) == 0


def test_atr20_simple_mean() -> None:
    start = datetime(2021, 1, 1, tzinfo=UTC)
    candles = [_c(0, 100, 110, 90, 100, start)]
    for i in range(1, 21):
        candles.append(_c(i, 100, 110, 90, 100, start))
    assert _atr(candles, 20, 20) == Decimal("20")


def test_entry_fills_next_open_not_signal_close() -> None:
    candles = _flat(58, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("101"))
    candles[55] = _set(candles[55], close=Decimal("102"), high=Decimal("106"), low=Decimal("99"))
    candles[56] = _set(candles[56], open=Decimal("110"), high=Decimal("111"), low=Decimal("90"))
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert len(res.trades) == 1
    assert Decimal(res.trades[0].entry_fill) == Decimal("110")


def test_stop_fixed_at_entry_fill_minus_2atr_signal() -> None:
    candles = _base_breakout()
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    t = res.trades[0]
    atr = Decimal(t.stop_distance_price) / Decimal("2")
    assert Decimal(t.stop_price) == Decimal(t.entry_fill) - Decimal("2") * atr


def test_stop_gap_through_fills_at_open() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57], open=Decimal("70"), high=Decimal("71"), low=Decimal("69"), close=Decimal("70")
    )
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert len(res.trades) == 1
    assert res.trades[0].exit_reason == "stop_loss"
    assert Decimal(res.trades[0].exit_fill) == Decimal("70")


def test_intrabar_stop_beats_channel_exit() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57], open=Decimal("95"), high=Decimal("96"), low=Decimal("70"), close=Decimal("80")
    )
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert res.trades[0].exit_reason == "stop_loss"


def test_pending_channel_exit_but_gap_stop_wins_at_open() -> None:
    candles = _base_breakout()
    # Bar 57 closes below lower channel => schedules next-open channel exit.
    candles[57] = _set(
        candles[57], open=Decimal("95"), high=Decimal("96"), low=Decimal("94"), close=Decimal("94")
    )
    # Bar 58 opens through stop; stop must take precedence over pending channel exit.
    candles[58] = _set(
        candles[58], open=Decimal("70"), high=Decimal("71"), low=Decimal("69"), close=Decimal("70")
    )
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert len(res.trades) == 1
    assert res.trades[0].exit_reason == "stop_loss"
    assert Decimal(res.trades[0].exit_fill) == Decimal("70")


def test_no_same_bar_reentry_after_exit() -> None:
    candles = _base_breakout()
    candles[57] = _set(
        candles[57],
        open=Decimal("95"),
        high=Decimal("200"),
        low=Decimal("70"),
        close=Decimal("150"),
    )
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert len(res.trades) == 1
    assert res.trades[0].exit_reason == "stop_loss"


def test_end_of_data_liquidation() -> None:
    candles = _base_breakout()
    for i in (56, 57):
        candles[i] = _set(candles[i], low=Decimal("95"))
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    assert res.trades[0].exit_reason == "end_of_data_liquidation"


def test_exposure_cap_binds_and_effective_risk_reported() -> None:
    candles = _flat(58, 100.0)
    for i in range(55):
        candles[i] = _set(candles[i], high=Decimal("100.2"), low=Decimal("99.8"))
    for i in range(36, 56):
        candles[i] = _set(
            candles[i],
            high=Decimal("100.2"),
            low=Decimal("99.8"),
            close=Decimal("100"),
            open=Decimal("100"),
        )
    candles[55] = _set(
        candles[55],
        close=Decimal("100.3"),
        high=Decimal("100.4"),
        low=Decimal("99.8"),
        open=Decimal("100"),
    )
    for i in (56, 57):
        candles[i] = _set(
            candles[i],
            open=Decimal("100"),
            high=Decimal("100.2"),
            low=Decimal("99.8"),
            close=Decimal("100"),
        )
    res = run_backtest(candles, costs=_costs(), config=Config(), initial_equity=Decimal("1000"))
    t = res.trades[0]
    assert t.cap_binding in {"exposure_cap", "cash_cap", "exposure_and_cash_cap"}
    assert Decimal(t.effective_risk_at_entry_pct) < Decimal("0.01")
    assert Decimal(t.target_risk_pct) == Decimal("0.01")


def test_fee_aware_sizing_never_exceeds_cash() -> None:
    candles = _base_breakout()
    res = run_backtest(
        candles,
        costs=_costs("0.01", "0.01", "0.01"),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    t = res.trades[0]
    assert Decimal(t.notional) <= Decimal("1000")
    assert Decimal(res.final_equity) > Decimal("0")


def test_determinism_same_inputs_same_outputs() -> None:
    candles = _base_breakout()
    candles[60] = _set(candles[60], low=Decimal("70"))
    costs = _costs("0.0013", "0.0006", "0.0006")
    a = run_backtest(candles, costs=costs, config=Config(), initial_equity=Decimal("1000"))
    b = run_backtest(candles, costs=costs, config=Config(), initial_equity=Decimal("1000"))
    assert summary(a) == summary(b)
    assert [t.__dict__ for t in a.trades] == [t.__dict__ for t in b.trades]


def test_no_lookahead_mutating_future_does_not_change_past_decision() -> None:
    candles = _base_breakout()
    costs = _costs()
    base = run_backtest(candles, costs=costs, config=Config(), initial_equity=Decimal("1000"))
    mutated = list(candles)
    for j in range(60, 70):
        mutated[j] = _set(
            mutated[j],
            open=Decimal("999"),
            high=Decimal("1005"),
            low=Decimal("995"),
            close=Decimal("999"),
        )
    res2 = run_backtest(mutated, costs=costs, config=Config(), initial_equity=Decimal("1000"))
    assert base.trades[0].entry_fill == res2.trades[0].entry_fill
    assert base.trades[0].signal_bar_index == res2.trades[0].signal_bar_index


def test_accounting_reconciliation() -> None:
    candles = _base_breakout()
    candles[65] = _set(candles[65], low=Decimal("70"))
    res = run_backtest(
        candles,
        costs=_costs("0.0013", "0.0006", "0.0006"),
        config=Config(),
        initial_equity=Decimal("1000"),
    )
    net_sum = sum((Decimal(t.net_pnl) for t in res.trades), Decimal("0"))
    assert Decimal(res.final_equity) == Decimal(res.initial_equity) + net_sum


def test_cost_mapping_matches_scenarios() -> None:
    conservative = BacktestCosts(
        fee_rate=Decimal("0.0013"),
        spread_rate=Decimal("0.0030"),
        slippage_rate=Decimal("0.0005"),
        latency_bars=1,
    )
    price = Decimal("100")
    buy = apply_slippage(price, "buy", conservative)
    sell = apply_slippage(price, "sell", conservative)
    rt_adverse = (buy - price) / price + (price - sell) / price
    rt_fees = conservative.fee_rate * 2
    total = (rt_adverse + rt_fees) * Decimal("10000")
    assert total == Decimal("96")


def test_dataset_hash_and_fingerprint_contract() -> None:
    assert file_sha256(DATASET) == DATASET_SHA256
    candles = load_candles(
        DATASET,
        allow_test_period=False,
        start=datetime(2021, 1, 1, tzinfo=UTC),
        end_exclusive=datetime(2021, 1, 2, tzinfo=UTC),
    )
    assert len(candles) == 6
    assert len(fingerprint(candles)) == 16


def test_loader_rejects_test_period_by_default() -> None:
    with pytest.raises(ValueError, match="test period touched"):
        load_candles(DATASET, allow_test_period=False)


def test_loader_accepts_only_when_explicit(tmp_path: Path) -> None:
    # Synthetic dataset with a bar in test period - verifies guard only, no perf.
    import hashlib
    import json

    rows = []
    start = datetime(2024, 7, 1, tzinfo=UTC)
    for i in range(6):
        ot = start + timedelta(hours=4 * i)
        rows.append(
            {
                "symbol": "BTCUSDT",
                "timeframe": "4h",
                "open_time": ot.isoformat().replace("+00:00", "Z"),
                "close_time": (ot + timedelta(hours=4)).isoformat().replace("+00:00", "Z"),
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.0,
                "volume": 1.0,
                "is_closed": True,
            }
        )
    p = tmp_path / "d.json"
    p.write_text(json.dumps(rows))
    sha = hashlib.sha256(p.read_bytes()).hexdigest()

    from app.services.backtest.stage3al.btcusdt_4h_donchian_55_20 import load_candles as lc

    # without allow flag -> reject
    with pytest.raises(ValueError, match="test period touched"):
        lc(p, expected_sha256=sha, allow_test_period=False)
    # with explicit allow flag -> load (guard only)
    loaded = lc(p, expected_sha256=sha, allow_test_period=True)
    assert len(loaded) == 6
