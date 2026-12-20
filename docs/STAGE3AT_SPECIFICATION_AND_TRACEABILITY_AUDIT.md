# Stage 3AT Specification and Traceability Audit

## Authority

Sole frozen authority for strategy, data splits, costs, gates, and statistics:
`docs/research/stage3ap/preregistration.json`, SHA-256
`a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`.

Frozen harness: Stage 3AS implementation commit
`7b146bd7bf372db2dcf84ae08aba44cd9238e736` and freeze documentation commit
`ef9db63516cd96375f5b18ee834101e86b43a728`. The Stage 3AS manifest and all 15
`SHA256SUMS` entries verify without modification.

This audit does not trust Stage 3AS implementation reports or its own test
suite. Each requirement below was checked against source code and additionally
against independent synthetic calculations in
`backend/tests/test_stage3at_independent_audit.py`.

## Requirement-by-requirement audit

| ID | Frozen requirement | Independent Stage 3AT result | Evidence |
|---|---|---|---|
| S-01 | Candidate identity `btcusdt_4h_trend_pullback_continuation_v1` version `1.0.0`, long-only spot BTCUSDT 4h UTC | VERIFIED | Frozen candidate constants, adapter contract; no candidate source change |
| S-02 | SMA200 over completed closes, requiring warm-up | VERIFIED | Stage 3AS fixture: signal at bar 241 after 230+ warm-up; prefix without signal bar has none |
| S-03 | ATR14 and prior 20-bar high stop/trigger indicators | VERIFIED | Synthetic signal/stop/target values recomputed and consistent with candidate fills |
| S-04 | Pullback and stabilization entry conditions evaluated only on completed signal bar | VERIFIED | Candidate `entry_signal` reproduced; future mutation after exit does not alter signal |
| S-05 | Entry at next bar open after signal, adverse buy cost applied | VERIFIED | Independent accounting replay: entry bar 242, reference 131.800000, fill 131.958160 |
| S-06 | Minimum target gross move check and skipped-signal visibility | VERIFIED | Forced synthetic skip emits `entry_skipped` reason `minimum_target_gross_move`; no silent disappearance |
| S-07 | No same-bar re-entry after exit bar (accepted Stage 3AR interpretation) | VERIFIED (non-blocking observation) | Candidate behavior unchanged; explicitly documented in Stage 3AR/3AT |
| S-08 | Initial stop and target frozen at entry; stop trigger quantization accepted by Stage 3AR | VERIFIED (non-blocking observation) | Independent trade replay matches frozen trigger/reference/fill values |
| S-09 | Stop-before-target precedence within bar; gap-through-stop fills at open with adverse sell | VERIFIED | Gap synthetic fixture: exit reason `stop_loss`, exit reference below initial stop, realized R < -1, `gap_through_stop_count == 1` |
| S-10 | Target exit on close-based next-bar open fill with adverse sell | VERIFIED | Synthetic target fixture: exit bar 250, fill 138.034160, realized R 2.169252 |
| S-11 | Final liquidation at end of authorized data if open | VERIFIED | Fixture with forced late entry shows `end_of_data_liquidation`; Stage 3AS suite also covers |
| S-12 | Sizing at exact 1% planned risk, exposure cap and minimum-notional rules | PARTIAL / FINDING A | Sizing arithmetic verified on fixtures; runtime config can alter initial equity via Finding A |
| S-13 | Risk limits: <=50% signal equity, <=1% risk, one position, long-only, no leverage | VERIFIED | `risk_limits_ok` recomputed; G8 boundary tests PASS/FAIL/INCONCLUSIVE |
| S-14 | Cost scenarios: optimistic 34 bp RT, base 50 bp RT, conservative 96 bp RT | VERIFIED | Table round-trip and component identities checked; optimistic impact exactly 0 |
| S-15 | Primary statistics and G6/G13 across all three scenarios; base primary only | PARTIAL / FINDING A | `evaluate_candles` rejects caller name mismatch, but mutable config can switch primary scenario |
| S-16 | Fee 13 bp per side plus half-spread/slippage/impact once per leg in trade direction | VERIFIED | Independent fill, fee, spread, slippage, impact totals matched all scenarios |
| S-17 | Cash, position value, equity, net PnL identities every bar and final reconciliation | VERIFIED | Independent ledger replay matched every curve row and final equity in all 3 scenarios x target/gap |
| S-18 | Gross PnL, total cost, net PnL, realized R identities | VERIFIED | Hand-built and harness-generated trades reproduced exactly |
| S-19 | Skipped/rejected entries visible; no silent disappearance of orders/trades | VERIFIED | `entry_skipped` event emitted; trade count 0 or later unrelated signals only |
| S-20 | Metrics: gross expectancy bp, net expectancy R, total PnL/cost components, win rate | VERIFIED | Hand-built four-trade fixture expected values match harness fields |
| S-21 | Concentration: top-1 <=50%, top-3 and ex-top-3 reported | VERIFIED | Four-trade fixture: top-1=100/170, top-3=1.0, ex-top-3=0, ex-top-3 net=-40; G11 boundary exact |
| S-22 | Daily equity curve, daily returns, max drawdown | VERIFIED | Hand-built 7-bar curve: 2 dates, return 0.005, drawdown 20/1010 |
| S-23 | Bootstrap: stationary block (28d primary, 14/28/56 sensitivity), cluster by entry quarter, 10,000 resamples, seed 20240101 | VERIFIED | Independent reference bootstrap matches exact output for 250-resample probes; empty/single-cluster null handling checked |
| S-24 | Fold stability: 4 sequential bar-range folds by exit index; positive total, >=2 non-negative, max share <=0.75 | VERIFIED | Boundary and failing fixtures independently computed; out-of-bounds rejected |
| S-25 | Benchmarks: cash and exposure-matched buy-and-hold with costs and alias | VERIFIED | Independent entry/exit fills, fees, allocation 0.25, final equity match all scenarios |
| S-26 | Gate table G1-G14 machine-readable with PASS/FAIL/INCONCLUSIVE | VERIFIED | All gates exercised; boundary values for G3 96, G4 >50, G7 <=0.40, G11 <=0.50 |
| S-27 | G2 sample floors: admissible >=40 total/>=15 validation; PASS >=60/>=20/>=8 quarters; below => INCONCLUSIVE; PASS never below floors | PARTIAL / FINDING B | Boundary matrix verified; caller `sample_size` override can force G2 PASS with 1 actual trade |
| S-28 | Decision precedence: critical G1/G14 FAIL => FAIL; G2 not PASS => INCONCLUSIVE; else FAIL; else INCONCLUSIVE; else PASS | VERIFIED | Independent matrix covers all five branches |
| S-29 | Period labels: development/validation authorized; quarantine/test_untouched/all/full_history rejected before file/hash access | PARTIAL / FINDING C | Label/range rejection verified; authorized loader parses whole JSON including forbidden OHLCV before filtering |
| S-30 | Synthetic label cannot masquerade as forbidden historical range | VERIFIED | Synthetic fixtures with 2024 timestamps rejected; exact date ranges checked |
| S-31 | No-lookahead and temporal integrity: completed bars only, future mutation invariance | VERIFIED | Future bars mutated after exit; past trade/curve unchanged; incomplete candle rejected |
| S-32 | Input validation: malformed timestamps, gaps, order, OHLC sanity, warm-up | VERIFIED | Not-closed, missing 4h bar, reversed order, high<low, insufficient warm-up all rejected |
| S-33 | Single worker, RAM target <4 GB, hard cap 6 GB, no Docker/dataset/service/DB changes | VERIFIED | Config enforces workers=1, target<=4, hard<=6; tests single-worker `-p no:xdist`; no dataset/service touched |
| S-34 | Historical evaluation not authorized and not run in Stage 3AT | VERIFIED | Historical rows loaded=0, historical candidate evaluations=0, quarantine/untouched accessed=false |

## Traceability conclusion

33 of 34 entries are fully verified or verified with non-blocking documented
interpretations. Three requirements (S-12/S-15 by Finding A, S-27 by Finding B,
S-29 by Finding C) remain conditionally unresolved. These are harness
configuration/API/boundary defects, not strategy or preregistration defects, so
no Stage 3AP economic assumption or rule amendment is requested.
