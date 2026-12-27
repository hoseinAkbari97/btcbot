# Stage 3AY Regression Test Report

## Scope and test-only guarantees

All Stage 3AY tests and fixtures are deterministic synthetic 4h candles or
synthetic serialized artifacts. No historical OHLCV row was loaded, parsed, or
evaluated. No quarantine or untouched-test data was accessed. No database,
Docker, production, DEMO, or LIVE state was modified. Tests ran single-worker
with `-o addopts='' -p no:xdist`.

## Dedicated Stage 3AY suite

`backend/tests/test_stage3ay_remediation.py` contains **116 deterministic
tests**:

- **R1 configuration provenance (36 dedicated test cases: 11 config-hash
  variants, 23 embedded-config mutations applied to both periods, and 2
  controls):** null/missing/empty/whitespace/all-zero/uppercase/overlong/
  boolean/integer/list/`str`-subclass config hash rejection; embedded config
  exact-field/type/value/serialization mutations on both sides; top-level cost
  table alternate serialization; forged `EvaluationConfig` subclass rejection
  without invoking overrides; JSON round-trip positive control.
- **R2 source-report trust (37 tamper variants each applied to both periods
  plus evidence and false-PASS controls):** scenario summary return/equity/count/residual/reconciliation
  tampering; cost sensitivity return/alias/flag tampering; risk flag; ledger
  audit booleans/count/cash/by-scenario; benchmark full/risk-matched/alias/cash/
  reference-price/exposure/definition tampering; candidate curve cash/equity/
  timestamp; scenario curve; candidate net return/equities/count/reconciliation;
  statistics count; gap-stop count/schema; regime half-year/context rows;
  source decision `PASS`/`FAIL`; candidate evidence mismatch; tampered source
  claims cannot forge combined `PASS`; both development and validation sides.
- **R3 economics and accounting (35 trade-mutation cases applied across all
  scenario trade copies plus risk/ledger/false-PASS controls):** zero/negative quantity; zero/negative prices; zero/
  negative stop trigger/fill/target; target below minimum move; zero planned/
  initial/effective risk; wrong entry/exit adverse fills; wrong stop fill;
  quantity off step; notional/fee/fee-sum/component/total-cost mismatches;
  negative costs; wrong gross/net/realized-R/risk identities; cap-binding
  mismatch; stop-trigger relation mismatch; non-finite PnL; planned-risk
  inflation versus signal equity; zero-cost impossible 40/20 false-PASS
  reproduction; curve/ledger/exposure rejection.
- **Adversarial combinations and prior-stage preservation:** combined
  development+validation tampering, source tamper on either side, forged
  source claims with canonical evidence intact, all five Stage 3AV exploit
  regressions, deterministic repeatability, positive short-sample
  `INCONCLUSIVE` control, and valid 40/20/8-quarter synthetic
  `PASS` control with monotonic scenario cost sensitivity.

## Promotion of Stage 3AX strict-xfail findings

The four strict-xfail regression tests from Stage 3AX were promoted to direct
passing assertions in `backend/tests/test_stage3ax_independent_audit.py` and
the Stage 3AY suite also independently covers them:

1. `test_a2_null_declared_config_hash_must_be_rejected` — now raises on
   `config_hash=null`.
2. `test_r2_tampered_source_summaries_must_be_rejected` — now raises on
   tampered source summaries/claims instead of accepting/publishing them.
3. `test_r3_economically_impossible_artifacts_must_not_yield_pass` — now
   raises instead of returning false `PASS`.
4. `test_r3_negative_quantity_trade_must_be_rejected` — now raises on
   `quantity=-1.000000`.

All five Stage 3AV exploit regressions remain present and passing in
`test_stage3av_independent_audit.py` (and are re-exercised in the Stage 3AY
suite): forged configuration object with copied hash, serialized embedded
config mutation, formatting-variant duplicate count inflation, fabricated split
and validation label, and injected trade contradicting skipped event.

Earlier Stage 3AS/3AT/3AU/3AV/3AW/3AX synthetic fixtures were updated to use
coherent synthetic artifacts from `_stage3ay_artifact_helpers.py` where
required; original assertions were preserved. The Stage 3AT authoritative
source-hash pin was updated to the Stage 3AY re-frozen source hashes.

## Verification results

Commands used `PYTHONPATH=.:backend` and single-worker pytest.

| Verification | Result |
| --- | --- |
| Dedicated Stage 3AY suite, `PYTHONHASHSEED=0` | **116 passed** |
| Dedicated Stage 3AY suite, `PYTHONHASHSEED=1` | **116 passed** |
| Dedicated Stage 3AY suite, `PYTHONHASHSEED=999` | **116 passed** |
| Targeted required suites, `PYTHONHASHSEED=0` | **565 passed** |
| Targeted required suites, `PYTHONHASHSEED=1` | **565 passed** |
| Targeted required suites, `PYTHONHASHSEED=999` | **565 passed** |
| Full relevant Stage 3* suites excluding unrelated Stage 3Q, seed 0 | **623 passed** |
| Ruff check on Stage 3AS package and affected/new tests | **All checks passed** |
| Ruff format check on Stage 3AS package and affected/new tests | **11 files already formatted** |
| Strict mypy on `backend/app/services/backtest/stage3as` | **Success: no issues found in 8 source files** |
| Frozen configuration reconstruction/hash check | **Equal to frozen hash** |
| Frozen preregistration and candidate SHA-256 check | **Unchanged** |

Per-suite counts at the Stage 3AY verification freeze:

- `test_stage3ay_remediation.py`: 116 passed
- `test_stage3as_harness.py`: 68 passed
- `test_stage3at_independent_audit.py`: 25 passed
- `test_stage3au_remediation.py`: 28 passed
- `test_stage3av_independent_audit.py`: 58 passed
- `test_stage3aw_trust_boundary.py`: 46 passed
- `test_stage3ax_independent_audit.py`: 99 passed (all four prior xfails direct)
- `test_stage3aq_trend_pullback_continuation.py`: 41 passed
- `test_stage3ar_independent_audit.py`: 23 passed
- `test_stage3al_btcusdt_4h_donchian_55_20.py`: 19 passed
- `test_stage3am_harness_audit.py`: 42 passed

Targeted total: 565 passed. Full relevant total: 623 passed.

## Exclusions

`backend/tests/test_stage3q_operational_invariants.py` was excluded as an
unrelated operational Docker/PostgreSQL environment test (local Settings
database port mismatch), consistent with prior Stage 3AW/3AX verification and
unrelated to Stage 3AY. All other `backend/tests/test_stage3*.py` suites were
run in the full relevant command with zero failures.

## Determinism

The dedicated Stage 3AY suite produced identical `116 passed` under
`PYTHONHASHSEED=0`, `1`, and `999`. The full targeted required suite also
produced identical `565 passed` under all three hash seeds.

## Safety record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical backtests or performance metrics run: **0**
- Quarantine accessed: **false**
- Untouched test period accessed: **false**
- Dataset/database/volumes/services/production/DEMO/LIVE modified: **false**
- Docker build performed: **false**
- Workers: **1**
- Synthetic fixtures only: **true**
