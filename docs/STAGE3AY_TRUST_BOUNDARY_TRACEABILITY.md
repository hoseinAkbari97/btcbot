# Stage 3AY Trust Boundary Traceability

## Required order and implementation trace

The Stage 3AY trust boundary executes in the required order. No later step
publishes results if an earlier step rejects the artifact.

| Step | Required stage | Implementation (`stage3as/integrity.py` unless noted) | Evidence / failure rejection | Stage 3AY coverage |
| --- | --- | --- | --- | --- |
| 1 | Provenance and frozen configuration | `validate_config(FROZEN_CONFIG)`, `_validate_artifact_provenance`, `validate_artifact_config`, `validate_artifact_cost_table` | Exact frozen identity, non-empty exact-string independently matched `config_hash`, exact embedded config fields/serialization/cost table/splits/periods/preregistration; forged config subclass rejected before override | R1 matrix, top-level config-hash matrix, alternate serialization tests, subclass/positive controls |
| 2 | Schema and period | `_validate_artifact_provenance`, `extract_period_metadata`, `validate_period_window`, `canonicalize_trades`, `canonicalize_events` | Exact required top-level keys, version/strategy/preregistration identity, frozen split labels/start/end/bars, candidate/statistics/ledger sections, exact trade/event schemas and canonical Decimal/UTC normalization | Prior Stage 3AW period/schema/semantic identity regressions preserved; Stage 3AY fixture tests |
| 3 | Canonical evidence and duplicate/conflict rejection | `canonicalize_trades`, `canonicalize_events`, `validate_trade_time_and_bar`, `reconcile_trades_and_events` | Unique semantic trade identity, no duplicate IDs/conflicts, chronological lifecycle, one position, required fills, final liquidation only on final bar | Stage 3AW B1/B3 regressions; Stage 3AY source-evidence mismatch tests |
| 4 | Event/trade reconciliation | `reconcile_trades_and_events`, `_validate_event_economics`, `_signal_events` | Entry/skip/fill/exit matching, latency, reasons, fill prices/quantities/PnL consistency, event sign/schema economics, signal ATR/target linkage | Stage 3AW B3 regressions; Stage 3AY event-schema/economic tampering; 3AV B3 preserved |
| 5 | Economics, accounting, ledger, and risk | `_validate_scenario_evidence` → `_validate_scenario_result` → `_validate_trade_economics`, `_validate_sizing_and_cap`, `_validate_curve_ledger`, `_risk_limits_ok` | Positive values, fills, fees, cost components, total cost, gross/net/R identities, exact stop/target relations, 1%-of-actual-signal-cash planned risk, cap binding/quantity, exposure/cash limits, full ledger replay and equity identity under all three scenarios | R3 35-variant matrix, planned-risk inflation, curve/ledger/exposure tests, zero-cost false-PASS rejection, scenario evidence tampering |
| 6 | Derived benchmarks, curves, and scenarios | `_validate_scenario_summaries`, `_validate_cost_sensitivity`, `_validate_ledger_audit`, `_validate_benchmarks`, candidate scenario equality, `_derive_gap_stop_report`, `_validate_regime_analysis` | Recompute scenario returns/summaries/cost monotonicity/risk flag/ledger audit/benchmark rows/exposure/Candidate base evidence; reject any mismatch; gap report derived; regime half-year derived and context rows arithmetic-validated | R2 matrix (37 variants), candidate/scenario/event mismatch tests, positive formula controls |
| 7 | Sample counts and period statistics | `harness.py::combine_period_results` using `ValidatedSourceArtifact.window`, validated trades/curves | Pooled trade/validation/quarter counts derived from canonical validated trades; validation trades shifted by exact period bars; validation money scaled for pooled analysis only; pooled ledger reconciliation computed | Positive 40/20/8 PASS control; Stage 3AW sample-floor boundary tests preserved |
| 8 | Gates | `harness.py::combine_period_results` → `_gate_metrics_for`, `build_gate_table` | Gate metrics/gates/decision recomputed solely from validated/recomputed evidence; source `gates`/`gate_metrics` claims ignored; source `decision` required `INCONCLUSIVE` and combined source decisions derived from validated artifacts | Forged source gate/report claim tests; Stage 3AV/3AW gate precedence and sample-boundary regressions preserved |
| 9 | Reports | `harness.py::combine_period_results` output | Combined report contains canonical pooled trades/curve, recomputed scenario/benchmark/risk/ledger/gap/regime evidence, recomputed gate table/decision, validated source-period decisions | Determinism tests, positive controls, JSON schema compatibility in prior harness suites |

## Boundary guarantees

- No raw caller claim is consumed by combined gates or summary evidence.
- Rejection happens before derived results are returned; there is no partial
  combined output on invalid input.
- Both development and validation artifacts are fully validated before any
  pooled statistic or gate is derived.
- Source report fields that are intentionally ignored (`gates`, `gate_metrics`,
  informational commit metadata) cannot influence combined output even if
  tampered.
- Source report fields that are consumed must match recomputed canonical
  evidence exactly, or within the documented floating-derived tolerance where
  the field is a derived Python float.

## Out-of-scope / inherent artifact-only limits

- Stage 3AY does not re-read candles during combination. Therefore benchmark
  reference-price verification against the original first/last candle and
  trend/volatility context regrouping cannot be independently recomputed from
  the artifact alone; internal arithmetic and schema are validated, and
  half-year grouping is derived from canonical trades.
- Upstream dataset provenance is separately frozen and gated; no historical
  evaluation or data access was performed in Stage 3AY.
