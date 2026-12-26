# Stage 3AX Full Harness Correctness Audit

## Overall result

The economic, accounting, timing, gate, period, and determinism behavior of the
Stage 3AW re-frozen harness is independently verified on synthetic fixtures.
The five Stage 3AV findings are resolved. Two high-severity artifact trust
issues (`STAGE3AX-R2`, `STAGE3AX-R3`) and one low-severity provenance issue
(`STAGE3AX-R1`) remain; the overall decision is therefore **CONDITIONAL PASS —
SPECIFIC ISSUES REMAIN**.

## Independent synthetic expected values

A fresh deterministic synthetic 4h candle fixture was constructed independently
and fed to `evaluate_candles`. The resulting single trade and scenario ledgers
matched hand-derived frozen formulas exactly:

| Quantity | Independent expected value |
| --- | --- |
| Signal / entry / exit bars | `241 / 242 / 250` |
| Entry reference / fill price | `131.800000 / 131.958160` |
| Exit reference / fill price | `138.200000 / 138.034160` |
| Quantity | `3.789079` |
| Entry notional | `499.999893` |
| Gross PnL | `24.250106` |
| Entry fee / exit fee / fees | `0.650000 / 0.679929 / 1.329929` |
| Total cost | `2.557591` |
| Net PnL | `21.692515` |
| Realized R | `2.169252` |
| Base final equity | `1021.692515` |
| Optimistic final equity | `1022.528932` |
| Conservative final equity | `1017.543701` |
| Cost monotonicity | `true` (optimistic >= base >= conservative) |
| Risk limits | `true` |

These are the same frozen economic values expected from the Stage 3AP/3AQ
contract and match the independent Stage 3AV/3AW reported base values, while
being reproduced here from new synthetic inputs and hand calculations.

## Areas verified

- Signal has no future lookahead: mutating future bars does not change
  `entry_signal`; entry is exactly one bar after signal.
- Frozen Stage 3AQ execution contract and cost scenarios unchanged; only
  synthetic candles used.
- Independent gate threshold boundaries and decision precedence:
  - G2 40/15 admissibility and 60/20/8 PASS floors, including exact boundaries
    and below-floor cases;
  - G3 `>= 96` bp, G4 strictly `> 50` bp, G5 mean and lower CI `> 0`;
  - G6 base and conservative returns `> 0`, G7 drawdown `<= 0.40`;
  - G8 explicit risk-limit boolean, G9 strict candidate > cash and > exposure-
    matched benchmark;
  - G10 block/cluster agreement versus `INCONCLUSIVE` disagreement;
  - G11 top-1 share `<= 0.50`, G12 fold stability, G13 cost monotonicity,
    G14 ledger/accounting integrity;
  - Decision precedence: critical G1/G14 failure overrides G2; non-PASS G2
    overrides non-critical failures; otherwise any failure -> FAIL, otherwise
    any inconclusive -> INCONCLUSIVE, else PASS.
- Configuration exact-type/integrity, embedded artifact configuration,
  semantic trade duplicate/conflict handling, execution-event lifecycle,
  frozen period boundaries, sample derivation, and gate/report tampering
  rejection where implemented.
- End-of-data liquidation is accepted only on the final bar and requires an
  `exit_filled` event; moving it earlier is rejected.
- Repeated `evaluate_candles` calls on identical synthetic input produce
  identical outputs (deterministic bootstrap seed and ordering).
- Forbidden-period scanner never passes forbidden OHLCV payloads to
  `json.loads`; forbidden labels are rejected before file/hash/loader access.
- Full required suite determinism under `PYTHONHASHSEED=0`, `1`, and `999`,
  single worker (`-p no:xdist`, `-o addopts=''`).

## Newly confirmed residual findings affecting full harness correctness

1. **STAGE3AX-R1 (low):** source artifact with `config_hash: null` is accepted;
   embedded configuration is still validated. Strict xfail:
   `test_a2_null_declared_config_hash_must_be_rejected`.
2. **STAGE3AX-R2 (high):** `combine_period_results` consumes unvalidated source
   claims (`scenario_summaries`, `risk_limits_ok`, `ledger_audit`, `benchmarks`,
   `mark_to_market_curve`) in combined gates/risk evidence. Tampered values are
   accepted rather than rejected; e.g. forged scenario `net_return=999` is
   published in combined summaries and used for G6/G13. Code inspection also
   shows source `decision`, `gates`, `gate_metrics`, `repository_commit`,
   `gap_stop_report`, and `regime_analysis` are copied or ignored without
   consistency checks. Strict xfail:
   `test_r2_tampered_source_summaries_must_be_rejected`.
3. **STAGE3AX-R3 (high):** trade/event validation omits economic sign, fee/cost,
   risk, and ledger identities. A 40/20 artifact pair with zero-cost
   `gross=net=20` trades and matching forged source claims produced **all
   G1–G14 PASS**; negative quantity was accepted. Strict xfails:
   `test_r3_economically_impossible_artifacts_must_not_yield_pass`,
   `test_r3_negative_quantity_trade_must_be_rejected`.

These defects do not change the five Stage 3AV finding results (all
independently verified resolved), but they prevent an unqualified PASS or
historical evaluation authorization.

## Verification results

Single-worker, `-o addopts='' -p no:xdist`:

| Suite | Collected | Result |
| --- | ---: | --- |
| `test_stage3as_harness.py` | 68 | 68 passed |
| `test_stage3at_independent_audit.py` | 25 | 25 passed |
| `test_stage3au_remediation.py` | 28 | 28 passed |
| `test_stage3av_independent_audit.py` | 58 | 58 passed |
| `test_stage3aw_trust_boundary.py` | 46 | 46 passed |
| `test_stage3aq_trend_pullback_continuation.py` | 41 | 41 passed |
| `test_stage3ar_independent_audit.py` | 23 | 23 passed |
| `test_stage3al_btcusdt_4h_donchian_55_20.py` | 19 | 19 passed |
| `test_stage3am_harness_audit.py` | 42 | 42 passed |
| `test_stage3ax_independent_audit.py` | 99 | 95 passed, 4 strict xfailed |
| **Required combined** | **449** | **445 passed, 4 strict xfailed** |

- Required combined result was identical under `PYTHONHASHSEED=0`, `1`, and
  `999`: **445 passed, 4 xfailed** each.
- Full `test_stage3*.py` suite excluding the pre-existing unrelated local
  `test_stage3q_operational_invariants.py` Postgres-port test: **503 passed, 4
  strict xfailed** under `PYTHONHASHSEED=0`.
- Ruff check: `All checks passed!`
- Ruff format check: `14 files already formatted`.
- Mypy on `backend/app/services/backtest/stage3as`:
  `Success: no issues found in 8 source files`.
- Workers: **1**; RAM target **4 GB**, hard limit **6 GB** (frozen config).
- Historical OHLCV rows accessed for evaluation: **0**; historical candidate
  evaluations performed: **0**; quarantine accessed: **false**; untouched-test
  accessed: **false**; DEMO/LIVE/production state modified: **false**.
