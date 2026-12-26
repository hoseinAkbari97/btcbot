# Stage 3AX Trade and Event Reconciliation Audit

## Scope and result

This audit independently re-tested canonical trade identity (Stage 3AV B1) and
execution-event lifecycle reconciliation (Stage 3AV B3) using new synthetic
trade/event artifacts derived from newly constructed synthetic 4h candles.
Both Stage 3AV exploits are blocked by Stage 3AW. This audit found a separate
remaining economic-identity gap (`STAGE3AX-R3`).

## B1 — semantic duplicate trade identity

- **Original exploit:** trade rows with equivalent decimal text formatting
  (for example `"3.789079"` versus `"3.7890790"`) bypassed raw-string duplicate
  detection and inflated sample counts.
- **Independent reproduction:** fresh synthetic artifacts were mutated with
  decimal/timestamp formatting variants (`quantity`, `entry_price`, UTC
  `+00:00` vs `Z`), conflicting payloads sharing the same execution identity,
  duplicate trade identifiers, missing fields, extra fields, binary float
  values, NaN, invalid exit reason, and unknown cap-binding token.
- **Stage 3AW correction:** `canonical_decimal_string` performs exact Decimal
  normalization without binary float, rounding, NaN, or Infinity; timestamps
  are parsed as UTC-aware and normalized; integer/categorical fields are
  exact-typed; trade semantics use exact byte-canonical strings. Duplicate
  semantic records, duplicate identifiers, and conflicting records sharing the
  same `(signal_bar_index, entry_bar_index, exit_bar_index, timestamps)`
  execution identity are rejected before counts.
- **Independent verification:** each formatting variant normalized to the same
  canonical decimal; negative zero normalized to `"0"`; 30-digit precision was
  preserved without rounding and one-unit-last-digit differences remained
  distinguishable; naive timestamps were rejected; detailed offset timestamp
  normalized to UTC; semantic duplicates and conflicting identities were
  rejected; distinct genuine trades remained distinguishable and counted
  correctly.
- **Regression test result:** passed
  (`test_b1_decimal_canonicalization_exact_and_non_rounding`,
  `test_b1_timestamp_canonicalization_normalizes_offsets_and_rejects_naive`,
  `test_b1_semantic_decimal_and_timestamp_duplicates_rejected`,
  `test_b1_conflicting_same_identity_and_duplicate_ids_rejected`,
  `test_b1_genuinely_distinct_trades_remain_distinguishable`,
  `test_b1_missing_extra_float_and_invalid_category_rejected`).
- **Residual risk:** if the `Trade` dataclass gains fields, semantic identity
  and canonicalization rules must be extended explicitly. Economic sign and
  ledger-identity checks are absent; see `STAGE3AX-R3`.

## B3 — execution event lifecycle reconciliation

- **Original exploit:** a trade injected into a skipped-output artifact
  contradicted a recorded `entry_skipped` event but was accepted and counted.
- **Independent reproduction:** new artifact pairs were attacked with 13
  lifecycle/event mutations: skipped-contradiction, missing entry fill, missing
  exit fill, duplicate entry fill, duplicate exit fill, quantity mismatch,
  price mismatch, PnL mismatch, reversed event order, unknown event type, extra
  event field, open position at end, and unfilled pending signal. Additional
  tests reused one fill for two completed trades, injected a trade beside an
  `entry_skipped` event, and exercised valid/non-final end-of-data
  liquidation.
- **Stage 3AW correction:** canonical event schemas and full state-machine
  reconciliation enforce non-decreasing event chronology, pending-signal/
  active-position exclusivity, one-bar entry latency, exact entry/exit fill
  uniqueness (no missing, duplicate, or reused fills), match of entry/exit
  price, quantity, stop, target, cap binding, reason, fill, and net PnL, exit
  schedule/latency consistency, no pending signal/open position at artifact
  end, and final-bar requirement for end-of-data liquidation.
- **Independent verification:** all 13 attack variants plus reused-fill and
  skipped-event contradiction injections raised `ValueError`. A valid synthetic
  lifecycle with `entry_signal -> entry_filled -> exit_scheduled -> exit_filled`
  validated and combined with exactly one trade. A valid final-bar
  `end_of_data_liquidation` artifact was accepted without a scheduled exit;
  moving the liquidation to a non-final bar was rejected.
- **Regression test result:** passed
  (`test_b3_event_lifecycle_violations_rejected` 13 parametrized cases,
  `test_b3_reused_fill_cannot_support_two_completed_trades`,
  `test_b3_entry_skipped_artifact_with_injected_trade_rejected`,
  `test_b3_valid_synthetic_event_lifecycle_passes`,
  `test_end_of_data_liquidation_is_accepted_only_on_final_bar`).
- **Residual risk:** reconciliation validates lifecycle consistency but does
  not re-execute the candidate or re-derive economic identities without
  candles. It accepts economic contradictions as described under R3.

## STAGE3AX-R3 — economic signs and ledger identities not enforced

- **Defect:** canonical trade/event validation checks schema, type, timing,
  uniqueness, and matching event fields, but does not verify positive
  quantity/price/stop/risk, fee and adverse-cost formulas, gross/net PnL
  identities, realized R, initial risk, or `ledger_integrity`. The
  `statistics.risk_limits_ok` and `ledger_audit` source claims are also trusted
  by combination.
- **Independent reproduction 1:** a 40-development / 20-validation synthetic
  artifact pair was rewritten so every trade claimed `gross_pnl=20`,
  `net_pnl=20`, `fees=0`, and `total_cost=0`, with matching exit events and
  final equity. Combined with forged scenario summaries, risk/ledger booleans,
  benchmarks, and smoothed curves, `combine_period_results` returned a
  **PASS** with all gates G1–G14 `PASS` despite impossible zero-cost trades.
  Strict xfail:
  `test_r3_economically_impossible_artifacts_must_not_yield_pass`.
- **Independent reproduction 2:** setting trade and entry-fill quantity to
  `-1.000000` was accepted and counted. Strict xfail:
  `test_r3_negative_quantity_trade_must_be_rejected`.
- **Stage 3AW correction:** not addressed; lifecycle reconciliation only
  compares fields between trade and events.
- **Independent verification:** strict xfails confirm the unsafe acceptance
  behavior; all intended B1/B3 lifecycle attacks remain rejected.
- **Regression test result:** 2 strict xfails (`STAGE3AX-R3`).
- **Residual risk:** high for untrusted serialized artifacts; can combine with
  `STAGE3AX-R2` to fabricate a false PASS. Remediation should enforce exact
  economic/sign/ledger identities during artifact validation and reject
  inconsistent risk/ledger claims.

## Safety record

Only deterministic synthetic trade/event artifacts and synthetic candles were
used. Historical OHLCV rows accessed for evaluation: **0**; historical
candidate evaluations performed: **0**; quarantine accessed: **false**;
untouched-test accessed: **false**; DEMO/LIVE/production state modified:
**false**.
