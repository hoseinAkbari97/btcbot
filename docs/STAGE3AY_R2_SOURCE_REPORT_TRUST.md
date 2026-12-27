# Stage 3AY R2 — Source-Report Trust Remediation

## Finding

**STAGE3AX-R2 (high):** `combine_period_results` consumed unvalidated
source-report claims (`statistics.scenario_summaries`,
`statistics.risk_limits_ok`, `ledger_audit`, `benchmarks`,
`candidate.mark_to_market_curve`, and related source report fields). A tampered
scenario summary `net_return=999`, false risk/ledger flags, benchmark return
`-999`, and curve final equity `1` were accepted and published/used in derived
gates and evidence. Source `decision`, `gates`, `gate_metrics`,
`repository_commit`, `gap_stop_report`, and `regime_analysis` were also not
cross-validated.

## Root cause

Source artifacts did not carry complete scenario-level canonical evidence, and
combination trusted self-declared report fields instead of independently
validating or recomputing them. Gate evidence was assembled partly from raw
source claims.

## Remediation

### Canonical evidence added to artifacts

`evaluate_candles` now emits `scenario_evidence` containing, for each frozen
cost scenario (`optimistic`, `base`, `conservative`), the complete canonical
trade list, event list, mark-to-market curve, initial/final equity, net PnL
sum, reconciliation status/residual, and bars processed. Candidate base trades,
events, and curve are required to match the base scenario evidence exactly.

### Source-report validation and recomputation

`validate_source_artifact` now validates independently in fixed order:

1. frozen configuration/provenance (`config_hash`, embedded config, top-level
   cost table, frozen period/version/strategy/preregistration identity);
2. artifact schema and frozen period boundaries/bar counts;
3. canonical trade and event parsing with exact decimal/timestamp rules;
4. duplicate, conflict, and non-overlapping trade/event lifecycle
   reconciliation;
5. complete economic/accounting/risk validation under all three cost scenarios;
6. scenario evidence schema and per-scenario trade/event reconsideration,
   economic checks, curve ledger replay, and reconciliation;
7. candidate base-equity/final-equity/net-return/reconciliation consistency and
   exact base scenario trade/event/curve equality;
8. `statistics.scenario_summaries` schema, counts, equities, residuals, and
   `net_return` recomputed from scenario evidence;
9. `statistics.cost_sensitivity` returns and monotonicity flags recomputed from
   scenario returns;
10. `statistics.risk_limits_ok` recomputed from validated scenario risk limits;
11. `ledger_audit.base` and `by_scenario` schema, booleans, errors, counts, and
    replayed final cash recomputed against canonical scenarios;
12. benchmark rows and candidate exposure metrics recomputed from canonical
    evidence and frozen cost assumptions (exact formulas and aliases);
13. `gap_stop_report` derived exactly from validated trades;
14. `regime_analysis` half-year report derived exactly from validated trades,
    with context-row schema/count/arithmetic checks;
15. source-period decision constraint: must be exactly `INCONCLUSIVE`, because a
    single-period artifact lacks the validation sample context required for
    `PASS`/`FAIL`; combined `source_period_decisions` is emitted from the
    validated artifact result, not from raw claims.

### Combination consumes only validated evidence

`combine_period_results` validates both artifacts completely before deriving
anything. It uses the validated artifact's canonical trades, base curve,
scenario returns, benchmark returns, risk status, ledger status, gap report,
and regime data. It recomputes pooled statistics, scenario chaining, benchmark
chaining, ledger reconciliation, gates, and decisions from validated fields.

Source `gates` and `gate_metrics` are intentionally not trusted or consumed;
forged source gate claims cannot change combined gates. They remain ignored
rather than used as evidence.

## Before/after evidence

- **Before (Stage 3AX):** the tampered-source-summary reproduction was accepted
  and published the forged scenario return.
- **After (Stage 3AY):** the dedicated suite's 37 R2 tamper variants (applied to both development and validation sides) (scenario
  summaries, cost sensitivity, risk flag, ledger audit fields, benchmark rows
  and aliases, exposure fractions, curve rows, candidate returns/equities/
  reconciliation, statistics count, gap report, regime rows, and source
  decisions) are all rejected on both development and validation sides before
  combination. Tampered scenario/candidate/event evidence copies are rejected.

## Residual artifact-only limitations

- Benchmark reference prices are validated for positivity and exact internal
  arithmetic consistency against frozen cost formulas, but cannot be
  independently compared with the original first/last candle unless candle
  data is re-read. `combine_period_results` deliberately performs no candle
  re-read.
- Regime context rows are checked for schema, counts, totals, gross/net/cost
  identities, and bounded win rates; trend/volatility context regrouping itself
  cannot be independently recomputed without re-reading candles and the
  half-year section is independently derived from canonical trades.
- `repository_commit` metadata is informational and not used in gates/evidence;
  actual source provenance remains protected by the frozen commit/hash audit
  and source manifest records.

None of these limitations allow forged source claims to override combined gate
or evidence derivation. Actual historical dataset provenance remains gated
outside Stage 3AY, and no historical evaluation was performed.
