# Stage 3AO — Accounting and Risk Diagnostic Investigation

**Stage:** 3AO  
**Subject:** `_risk_limits_ok` diagnostic discrepancy identified in Stage 3AN  
**Frozen artifacts modified:** NO (Stage 3AL candidate and Stage 3AM harness unchanged)  
**Quarantine/untouched test used:** NO

## 1. What was investigated

Stage 3AN reported:

- the frozen harness checks notional against 50% of **initial** equity;
- the trade ledger showed exposure no greater than 49.9998% of **current**
  (signal-close) equity;
- effective risk at entry remained below 1%;
- harness output showed `risk_limits_ok=False` for validation.

This audit independently inspected the frozen harness source, the trade ledgers,
and the Stage 3AL sizing implementation, and checked whether the discrepancy
affects execution, accounting, or any rejection gate.

## 2. Source inspection

Frozen harness (`backend/app/services/backtest/stage3al/harness.py`,
SHA-256 `237a3297…1276`), `_risk_limits_ok()`:

```python
def _risk_limits_ok(result: Any, config: HarnessConfig) -> bool:
    equity = config.initial_equity
    for trade in result.trades:
        if _dec(trade.size) <= 0:
            return False
        if _dec(trade.notional) > equity * Decimal("0.50") + Decimal("0.000001"):
            return False
        if _dec(trade.effective_risk_at_entry_pct) > Decimal("0.01") + Decimal("0.000001"):
            return False
    ...
```

`equity` is the constant `config.initial_equity` (1000 USDT), not the equity at
the trade's signal bar.

Stage 3AJ v1.0.1 amendment sizing rule, implemented unchanged in the frozen
Stage 3AL candidate (`btcusdt_4h_donchian_55_20.py`, SHA-256 `b9d67969…109e6`):

- `planned_risk_amount = equity_at_signal_close * 0.01`
- `max_notional_by_exposure = 0.50 * equity_at_signal_close`
- capped notional = min(risk-sized, 50% exposure, fee-aware cash), then lot-rounded.

Therefore the correct diagnostic denominator is equity at signal close, which
grows above initial equity in a profitable period such as validation.

## 3. Independent ledger verification

Equity at signal close is recoverable from the frozen trade record as
`planned_risk_amount / 0.01`. Ledger checks for all three cost scenarios:

| Period | Scenario | Max notional / signal equity | Max effective risk at entry | Trades notional > 500 (50% of initial) | Harness `risk_limits_ok` |
|---|---|---:|---:|---:|---|
| Development | Optimistic | 0.49998682 | 0.9996% | 0 | True |
| Development | Base | 0.49998569 | 0.9988% | 0 | True |
| Development | Conservative | 0.49998740 | 0.9965% | 0 | True |
| Validation | Optimistic | 0.49999973 | 0.9996% | 6 | False |
| Validation | Base | 0.49999813 | 0.9988% | 6 | False |
| Validation | Conservative | 0.49999216 | 0.9965% | 6 | False |

No trade in either period exceeds 50% of the equity at its signal close, and no
trade exceeds the 1% target risk. The six validation trades exceeding 500 USDT
(notional 548.7–596.8 USDT) are all at most 50.0% of their 1154–1194 USDT
signal equity; five are explicitly flagged `cap_binding = exposure_cap`. The
extra validation trades exceeding 500 USDT are therefore not risk breaches.

## 4. Answers to the six required questions

1. **Is the diagnostic genuinely defective?**
   Yes, as a diagnostic against the frozen specification. `_risk_limits_ok`
   compares exposure to 50% of fixed initial equity rather than 50% of equity at
   signal close. It is correct only while equity ≤ initial equity.
2. **Did actual sizing respect the frozen specification?**
   Yes. Across all period/scenario ledgers, exposure was ≤ 49.999973% of signal
   equity and effective risk at entry was ≤ 0.9996% (≤ 1%), with one position at
   a time and no leverage.
3. **Did any trade exceed intended exposure or risk limits?**
   No. No trade exceeded 50% of current (signal-close) equity or 1% effective
   risk. Some trades exceeded 50% of *initial* 1000 USDT only because equity had
   grown above 1000 USDT.
4. **Did the defect affect any published performance metrics?**
   No. Returns, equity, PnL, costs, exposure, utilization, drawdown, statistics,
   and benchmarks are computed independently of `_risk_limits_ok`. The ledger
   reconciliation and independent reproduction confirm all published metrics.
5. **Is the issue purely diagnostic or does it affect execution/accounting?**
   Purely diagnostic. Execution used the frozen candidate's signal-equity cap;
   accounting records the actual notional, fees, and net PnL. Only the harness
   boolean gate field `risk_limits_ok` is affected.
6. **Does it change any rejection gate?**
   No. Development already FAILs G3, G4, G5, G6, G9, and G12 (G8 was True there).
   Validation is INCONCLUSIVE on G2 (13 < 15 trades) and G10 conservative
   disagreement; its G8 ledger compliance is PASS. Even if the diagnostic were
   corrected, the Stage 3AN rejection would be unchanged. Under frozen gate
   logic, leaving `risk_limits_ok=False` in validation could additionally have
   produced a FAIL if execution had reached that gate check; it did not change
   the observed per-period INCONCLUSIVE raw decision or the rejection.

## 5. Proposed correction (documented, NOT applied)

Per Stage 3AO instructions, the frozen Stage 3AM harness was not modified. For a
future harness revision (separate audited stage), the proposed correction is:

- record or derive `equity_at_signal_close` per trade (already recoverable as
  `planned_risk_amount / target_risk_fraction`, or expose it explicitly);
- check `trade.notional <= 0.50 * equity_at_signal_close + rounding_tolerance`;
- optionally retain an additional informational check against initial equity,
  clearly labelled, rather than using it as the risk-limit gate.

Any such change requires its own hash update, tests, and audit; it must not be
silently applied to the frozen Stage 3AM artifact.

## 6. Accounting reconciliation audit

Independent ledger recomputation confirms:

- net PnL sums match published values and `final_equity = 1000 + Σ net_pnl`
  within the frozen 6-decimal per-trade quantization tolerance (development
  optimistic residual `-0.000003 USDT` over 32 trades; others ≤ 1e-6);
- gross before-cost PnL minus fees and adverse price concession equals net PnL;
- fee and adverse-cost components sum to published totals;
- the adverse concession is decomposed into spread/slippage/impact shares by
  configured basis-point proportions, summing to total adverse costs;
- buy-and-hold benchmark final equities reproduce exactly (development
  569.087887; validation 2543.416833 under base cost).

There is no accounting defect and no double-applied cost.

## 7. Conclusion

The `_risk_limits_ok` discrepancy is a genuine but purely diagnostic frozen
harness defect affecting the validation `risk_limits_ok` boolean. The candidate
respected the frozen sizing and risk specification, published metrics and
accounting are unaffected, and the Stage 3AN rejection stands independently.
No correction was applied to frozen artifacts.
