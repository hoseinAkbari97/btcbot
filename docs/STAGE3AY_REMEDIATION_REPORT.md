# Stage 3AY Remediation Report

## Scope and objective

Stage 3AY remediates the three residual findings recorded by the Stage 3AX
independent re-audit:

- **STAGE3AX-R1** — artifact top-level `config_hash=null` was accepted.
- **STAGE3AX-R2** — `combine_period_results` trusted source-report claims such
  as `statistics.scenario_summaries`, `statistics.risk_limits_ok`,
  `ledger_audit`, `benchmarks`, and `candidate.mark_to_market_curve`.
- **STAGE3AX-R3** — economic, accounting, ledger, and risk invariants were not
  enforced, allowing negative quantities and zero-cost impossible trades plus
  forged report claims to yield a false G1–G14 `PASS`.

The remediation strengthens the shared artifact trust boundary in
`backend/app/services/backtest/stage3as/integrity.py`, removes trust in raw
source claims from `combine_period_results` in
`backend/app/services/backtest/stage3as/harness.py`, and adds a dedicated
deterministic Stage 3AY regression/adversarial suite.

No Stage 3AP preregistration value, frozen configuration value/hash, Stage 3AQ
candidate, cost assumption, or earlier audit artifact was changed. No
historical OHLCV data was loaded, parsed, or evaluated. No database, Docker,
production, DEMO, or LIVE state was modified.

## Before-remediation evidence (Stage 3AX)

Stage 3AX independently reproduced and recorded the following unresolved
behavior before Stage 3AY changes:

| Finding | Recorded pre-remediation reproduction | Pre-remediation result |
| --- | --- | --- |
| R1 | `test_a2_null_declared_config_hash_must_be_rejected`: set valid artifact `config_hash=null`; `validate_source_artifact` accepted it. | Accepted (strict xfail) |
| R2 | `test_r2_tampered_source_summaries_must_be_rejected`: changed scenario summary `net_return` to `999`, `risk_limits_ok` to false, `ledger_audit` false, benchmark return to `-999`, and curve final equity to `1`; `combine_period_results` accepted and published tampered scenario return `1020.6925150000001`. | Accepted and published (strict xfail) |
| R3 | `test_r3_economically_impossible_artifacts_must_not_yield_pass`: 40 development + 20 validation zero-cost trades with gross=net=20 and forged favorable reports produced decision `PASS`; `test_r3_negative_quantity_trade_must_be_rejected`: `quantity=-1.000000` was accepted. | False PASS / negative quantity accepted (strict xfails) |

The original Stage 3AX evidence remains unchanged in
`docs/research/stage3ax/independent_audit.json`.

## Remediation summary

### R1 — configuration provenance

- `validate_artifact_config` independently rebuilds the frozen configuration
  identity from the embedded artifact fields and compares its canonical JSON
  and SHA-256 to the frozen constants.
- The declared `config_hash` must have exact type `str`, be non-empty, and
  equal the independently reconstructed hash. `None`, missing, empty,
  whitespace, wrong case/length, non-string values, and `str` subclasses are
  rejected.
- Embedded configuration requires the exact frozen field set, exact types, and
  exact frozen serialization for decimal fields, cost table values, split
  timestamps, period lists, and block-sensitivity list. Alternative decimal
  spellings, tuple/list substitutions, offset timestamp spellings, and
  reordered period lists are rejected.
- Forged `EvaluationConfig` subclasses are rejected before any overridable
  method is called.

### R2 — source-report trust

- `evaluate_candles` emits complete `scenario_evidence` for all three frozen
  cost scenarios, including canonical trades, events, and mark-to-market curves.
- `validate_source_artifact` independently validates the provenance, schema,
  period membership, canonical trade/event parsing, lifecycle reconciliation,
  economics under all three cost scenarios, scenario evidence, candidate base
  evidence match, scenario summaries, cost sensitivity, risk limit aggregate,
  ledger audit, benchmarks, candidate mark-to-market curve, gap-stop report,
  and regime report.
- `combine_period_results` consumes only fields from validated artifacts.
  Scenario returns, benchmark returns, risk status, ledger status, gap-stop
  data, and source-period decisions are derived from validated objects rather
  than trusted source claims.
- Source `gates` and `gate_metrics` claims are never consumed; combined gates
  are recomputed from validated trades and recomputed pooled statistics.
- Source `decision` must be exactly `INCONCLUSIVE` for a single-period artifact
  (missing validation sample context cannot be `PASS`/`FAIL`); combined
  `source_period_decisions` is derived from the validated artifacts.

### R3 — economic, accounting, ledger, and risk invariants

- Positive quantities, prices, stops, targets, planned/initial risk, and
  effective risk are enforced exactly in canonical Decimal arithmetic.
- Adverse entry/exit fills, stop fills, quantity step floor, minimum notional,
  entry/exit fees, fee sum, cost components against frozen rates, total cost,
  gross PnL, net cash PnL identity, gross-minus-cost identity, realized R, and
  implied/effective risk are recomputed and checked.
- Sizing is independently recomputed from actual pre-entry ledger cash:
  `planned_risk_amount == 1% * cash_before_entry`, risk/exposure/cash candidate
  minimum, `cap_binding` token, quantity floor, 50% exposure cap, and available
  cash including entry fee.
- Mark-to-market curves are replayed from the frozen 1000 initial equity for
  every scenario, enforcing entry/exit ledger reconciliation, non-negative
  balances, one position at a time, positive mark-to-market while open, equity
  identity, and final cash/equity reconciliation.
- Ledger audit, risk-limit aggregate, benchmark files, and scenario summaries
  must agree with canonical evidence; forged booleans, returns, counts, or
  balances are rejected.

## Verification summary

All commands used single-worker pytest (`-o addopts='' -p no:xdist`).

| Verification | Result |
| --- | --- |
| Stage 3AY dedicated suite, `PYTHONHASHSEED=0` | **116 passed** |
| Stage 3AY dedicated suite, `PYTHONHASHSEED=1` | **116 passed** |
| Stage 3AY dedicated suite, `PYTHONHASHSEED=999` | **116 passed** |
| Targeted Stage 3AY/3AS/3AT/3AU/3AV/3AW/3AX/3AQ/3AR/3AL/3AM suite, seeds 0/1/999 | **565 passed** for each seed |
| Full relevant Stage 3* suites excluding unrelated Stage 3Q operational test, seed 0 | **623 passed** |
| Ruff check (Stage 3AS package and affected/new tests) | **All checks passed** |
| Ruff format check | **11 files already formatted** |
| Strict mypy on `backend/app/services/backtest/stage3as` | **Success: no issues found in 8 source files** |
| Frozen preregistration/config/candidate identity verification | **Verified unchanged** |

The four Stage 3AX strict-xfail regressions were promoted to direct passing
tests, and all five Stage 3AV exploit regressions remain passing.

## Remaining artifact-only limitations

The artifact trust boundary validates all claims against canonical evidence
contained in or derivable from the serialized artifact and frozen constants. It
does not re-read historical or synthetic candles during combination. Therefore:

- Benchmark reference prices are validated for positivity and exact internal
  arithmetic consistency, but cannot be independently compared to the original
  first/last candle without re-reading candle data.
- Regime context rows are validated for schema, counts, arithmetic totals, and
  half-year grouping, but trend/volatility context grouping cannot be
  independently regrouped without re-reading candle data.
- Actual upstream data provenance remains the responsibility of the frozen
  evaluation/load layer and remains separately gated. Stage 3AY performed no
  historical evaluation.

These limitations do not permit forged source-report claims in combination:
any tampered report field consumed by combined gates/evidence is rejected
before derivation.

## Decision

See `docs/STAGE3AY_REMEDIATION_DECISION.md`: **PASS**. This PASS does not
authorize historical evaluation, development/validation evaluation, quarantine
or untouched-test access, or Stage 3AZ. A fresh independent re-audit is
required before any further stage.
