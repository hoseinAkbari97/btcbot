"""Historical candle integrity checks.

The backtest engine assumes an ordered, gap-free, internally consistent candle
series. Nothing upstream guarantees that: a dataset can be imported with a
truncated tail, an API pull can duplicate a boundary bar, and a provider can
publish a candle whose high is below its low. None of those defects crash a
simulation — they silently change fills, indicators and the equity curve.

This module keeps the *checks* in one place, separate from the engine (which
must stay fast and strategy-focused) and from the importer (which has its own
quality gate for live pulls). A validation report is recorded with every
Stage 3AH run, so a later reader can see the exact series a result rests on
rather than trusting that it was clean.

Severity is explicit:

``fatal``
    Duplicate timestamps, out-of-order rows, invalid OHLC, naive timestamps or
    an incomplete candle. Any of these can corrupt accounting, so a run refuses
    to start (``raise_on_error=True``).
``warning``
    Gaps and zero-volume bars. Market closures and provider outages are real;
    the run may proceed, but the count and location must be reported.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.schemas.market_data import CandleData, Timeframe

ZERO = Decimal(0)

#: Tolerance for a bar's declared duration. A provider may stamp
#: ``...59.999`` as the close; that is one millisecond short of the theoretical
#: boundary and must not be reported as a misalignment.
_ALIGNMENT_TOLERANCE_SECONDS = 1.0


class DataQualityError(ValueError):
    """A candle series is not fit for a performance run."""

    def __init__(self, issues: Sequence[str]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(self.issues))


@dataclass(frozen=True)
class CandleGap:
    """A missing run of bars between two observed candles."""

    after: datetime
    before: datetime
    missing_bars: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "after": self.after.isoformat(),
            "before": self.before.isoformat(),
            "missing_bars": self.missing_bars,
        }


@dataclass
class DataQualityReport:
    """Everything the checks measured, including what passed."""

    symbol: str
    timeframe: str
    bars: int
    first_open: datetime | None
    last_close: datetime | None
    expected_bars: int
    missing_bars: int
    duplicate_timestamps: int
    duplicate_rows: int
    out_of_order: int
    naive_timestamps: int
    misaligned_bars: int
    invalid_ohlc: int
    non_positive_prices: int
    invalid_volume: int
    zero_volume_bars: int
    incomplete_bars: int
    misaligned_symbol_or_timeframe: int
    gaps: list[CandleGap] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)
    #: Bars whose declared duration is not one interval, or whose volume is
    #: zero. These are provider artefacts (maintenance windows, partial bars),
    #: not OHLC violations, so they are warnings rather than refusals — but a
    #: reader must be able to name them.
    suspect_bars: list[dict[str, Any]] = field(default_factory=list)

    @property
    def fatal_issues(self) -> list[str]:
        issues: list[str] = []
        if self.bars == 0:
            issues.append("candle series is empty")
        if self.duplicate_rows:
            issues.append(f"{self.duplicate_rows} duplicate timestamp rows")
        if self.out_of_order:
            issues.append(f"{self.out_of_order} out-of-order candles")
        if self.naive_timestamps:
            issues.append(f"{self.naive_timestamps} naive (non-UTC) timestamps")
        if self.invalid_ohlc:
            issues.append(f"{self.invalid_ohlc} candles violate OHLC relationships")
        if self.non_positive_prices:
            issues.append(f"{self.non_positive_prices} candles have non-positive prices")
        if self.invalid_volume:
            issues.append(f"{self.invalid_volume} candles have invalid volume")
        if self.incomplete_bars:
            issues.append(f"{self.incomplete_bars} candles are not closed")
        if self.misaligned_symbol_or_timeframe:
            issues.append(
                f"{self.misaligned_symbol_or_timeframe} candles disagree with the "
                "requested symbol/timeframe"
            )
        return issues

    @property
    def is_clean(self) -> bool:
        """True when every *fatal* check passed (gaps are warnings)."""
        return not self.fatal_issues

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "bars": self.bars,
            "first_open": self.first_open.isoformat() if self.first_open else None,
            "last_close": self.last_close.isoformat() if self.last_close else None,
            "expected_bars": self.expected_bars,
            "missing_bars": self.missing_bars,
            "duplicate_timestamps": self.duplicate_timestamps,
            "duplicate_rows": self.duplicate_rows,
            "out_of_order": self.out_of_order,
            "naive_timestamps": self.naive_timestamps,
            "misaligned_bars": self.misaligned_bars,
            "invalid_ohlc": self.invalid_ohlc,
            "non_positive_prices": self.non_positive_prices,
            "invalid_volume": self.invalid_volume,
            "zero_volume_bars": self.zero_volume_bars,
            "incomplete_bars": self.incomplete_bars,
            "misaligned_symbol_or_timeframe": self.misaligned_symbol_or_timeframe,
            "gap_count": len(self.gaps),
            "gaps": [gap.as_dict() for gap in self.gaps],
            "suspect_bars": list(self.suspect_bars),
            "fatal_issues": self.fatal_issues,
            "is_clean": self.is_clean,
            "examples": list(self.examples),
        }


def _is_naive(value: datetime) -> bool:
    return value.tzinfo is None or value.utcoffset() is None


def validate_candles(
    candles: Sequence[CandleData],
    *,
    timeframe: Timeframe | None = None,
    symbol: str | None = None,
    expected_start: datetime | None = None,
    expected_end: datetime | None = None,
    raise_on_error: bool = False,
    max_gap_examples: int = 20,
) -> DataQualityReport:
    """Validate one chronological candle series.

    ``expected_start`` / ``expected_end`` describe the *requested* window, not
    the observed one. When supplied, a series that begins late or ends early is
    quantified in ``missing_bars`` so a truncated import is visible instead of
    being mistaken for full coverage.
    """
    step = float(timeframe.seconds) if timeframe is not None else None

    first_open = candles[0].open_time if candles else None
    last_close = candles[-1].close_time if candles else None
    if first_open is not None:
        first_open = first_open if first_open.tzinfo else first_open.replace(tzinfo=UTC)

    report = DataQualityReport(
        symbol=symbol or (candles[0].symbol if candles else ""),
        timeframe=(
            (timeframe or candles[0].timeframe).value
            if candles
            else (timeframe.value if timeframe else "")
        ),
        bars=len(candles),
        first_open=first_open,
        last_close=last_close,
        expected_bars=0,
        missing_bars=0,
        duplicate_timestamps=0,
        duplicate_rows=0,
        out_of_order=0,
        naive_timestamps=0,
        misaligned_bars=0,
        invalid_ohlc=0,
        non_positive_prices=0,
        invalid_volume=0,
        zero_volume_bars=0,
        incomplete_bars=0,
        misaligned_symbol_or_timeframe=0,
    )
    if not candles:
        if raise_on_error:
            raise DataQualityError(report.fatal_issues)
        return report

    seen: set[datetime] = set()
    previous_open: datetime | None = None
    total_missing = 0

    for index, candle in enumerate(candles):
        open_time = candle.open_time
        close_time = candle.close_time

        if _is_naive(open_time):
            report.naive_timestamps += 1
        if _is_naive(close_time):
            report.naive_timestamps += 1
        naive_open = open_time.replace(tzinfo=UTC) if _is_naive(open_time) else open_time
        naive_close = close_time.replace(tzinfo=UTC) if _is_naive(close_time) else close_time

        if candle.symbol != report.symbol or candle.timeframe.value != report.timeframe:
            report.misaligned_symbol_or_timeframe += 1

        if open_time in seen:
            report.duplicate_timestamps += 1
            report.duplicate_rows += 1
        seen.add(open_time)

        if previous_open is not None:
            if naive_open < previous_open:
                report.out_of_order += 1
            elif step is not None:
                delta = (naive_open - previous_open).total_seconds()
                if delta > step + _ALIGNMENT_TOLERANCE_SECONDS:
                    missing = max(0, int(round(delta / step)) - 1)
                    total_missing += missing
                    report.gaps.append(
                        CandleGap(
                            after=previous_open,
                            before=naive_open,
                            missing_bars=missing,
                        )
                    )
                elif delta < step - _ALIGNMENT_TOLERANCE_SECONDS:
                    report.misaligned_bars += 1
        previous_open = naive_open

        if step is not None:
            declared = (naive_close - naive_open).total_seconds()
            if abs(declared - step) > _ALIGNMENT_TOLERANCE_SECONDS:
                report.misaligned_bars += 1
                report.suspect_bars.append(
                    {
                        "index": index,
                        "open_time": naive_open.isoformat(),
                        "duration_seconds": declared,
                        "volume": str(candle.volume),
                        "reason": "declared_duration_not_one_interval",
                    }
                )

        prices = (candle.open, candle.high, candle.low, candle.close)
        if any(not price.is_finite() for price in prices):
            report.invalid_ohlc += 1
        if any(price <= ZERO for price in prices):
            report.non_positive_prices += 1
        if candle.high < candle.low:
            report.invalid_ohlc += 1
        if candle.high < max(candle.open, candle.close):
            report.invalid_ohlc += 1
        if candle.low > min(candle.open, candle.close):
            report.invalid_ohlc += 1

        if candle.volume is None or not candle.volume.is_finite() or candle.volume < ZERO:
            report.invalid_volume += 1
        elif candle.volume == ZERO:
            report.zero_volume_bars += 1
            if not any(
                entry["index"] == index for entry in report.suspect_bars
            ):
                report.suspect_bars.append(
                    {
                        "index": index,
                        "open_time": naive_open.isoformat(),
                        "duration_seconds": (naive_close - naive_open).total_seconds(),
                        "volume": str(candle.volume),
                        "reason": "zero_volume",
                    }
                )

        if not candle.is_closed:
            report.incomplete_bars += 1

        if len(report.examples) < 10 and (
            candle.high < candle.low
            or candle.high < max(candle.open, candle.close)
            or candle.low > min(candle.open, candle.close)
        ):
            report.examples.append(
                f"bar {index} {naive_open.isoformat()}: "
                f"o={candle.open} h={candle.high} l={candle.low} c={candle.close}"
            )

    if step is not None and expected_start is not None and expected_end is not None:
        start = expected_start if expected_start.tzinfo else expected_start.replace(tzinfo=UTC)
        end = expected_end if expected_end.tzinfo else expected_end.replace(tzinfo=UTC)
        span = (end - start).total_seconds()
        report.expected_bars = int(round(span / step))
        # Every absent bar counts, whether it sits inside a gap or beyond a
        # truncated edge. Internal gap totals are reported separately in
        # ``gaps`` so a reader can tell the two apart.
        observed = len(candles) - report.duplicate_rows
        report.missing_bars = max(0, report.expected_bars - observed)
    else:
        report.expected_bars = len(candles) + total_missing
        report.missing_bars = total_missing

    report.gaps = report.gaps[:max_gap_examples]

    if raise_on_error and not report.is_clean:
        raise DataQualityError(report.fatal_issues)
    return report


__all__ = [
    "CandleGap",
    "DataQualityError",
    "DataQualityReport",
    "validate_candles",
]
