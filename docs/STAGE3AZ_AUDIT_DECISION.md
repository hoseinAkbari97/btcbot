# Stage 3AZ Independent Re-Audit Decision

## Decision

**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**

## Interpretation

Stage 3AY independently verifies as resolving the three original Stage 3AX
residual findings:

- **R1 (configuration provenance):** independently verified RESOLVED; only the
  exact frozen configuration with a valid exact non-empty string hash and
  independently reconstructed canonical identity is accepted, including across
  combined-period processing.
- **R2 (source-report trust):** original defect independently verified
  RESOLVED; all consumed source-report fields are validated/recomputed or
  ignored, and combined-period processing validates both complete artifacts
  before derivation. New residual issues F1/F3/F4 remain in report and schema
  handling.
- **R3 (economic/accounting invariants):** original defect independently
  verified RESOLVED; positive value, fill/fee/cost/PnL/R/risk/sizing/cash/curve
  and liquidation invariants are enforced with independent hand-calculated
  validation of profitable and losing gap-stop trades. New high-severity
  residual F2 remains because open marks are not bound to candle data.

All five Stage 3AV exploits (A1, A2, B1, B2, B3) remain blocked by direct
passing tests. Stage 3AT/3AU protections (frozen config, sample floors,
forbidden OHLCV boundary) remain effective. Frozen hashes are unchanged and the
forbidden data boundary was respected.

However, Stage 3AZ found four new issues, including one high-severity
trust-boundary/accounting issue:

- **F1 (Medium):** `_close_float` accepts `NaN` in report floats.
- **F2 (High):** open-position mark-to-market values are only internally
  consistent, not bound to candle closes; rewriting marks flips drawdown/G7 and
  the combined decision without changing trades/events/cash/final equity.
- **F3 (Medium):** regime context rows accept forged
  `gross_expectancy_bp`/`net_expectancy_r`/`win_rate`, arbitrary group names,
  and extra top-level keys, which are republished.
- **F4 (Low):** extra top-level/nested artifact keys and `str` subclass decision
  accepted; raw `regime_analysis` alias returned from validation.

Because PASS requires no unresolved high-severity trust-boundary or accounting
vulnerability, **PASS is not appropriate**. The original findings are resolved
and the remaining defects are specific and reproducible, so the decision is
**CONDITIONAL PASS — SPECIFIC ISSUES REMAIN**, not authorization for
evaluation. This stage does not authorize historical evaluation,
development/validation evaluation, quarantine access, untouched-test access, or
Stage 3BA.

## Required before evaluation authorization

1. Reject non-finite report floats in `_close_float` (F1).
2. Bind/replay mark-to-market open-position values against candle closes or
   canonical market evidence so rewriting marks cannot alter drawdown/G7 or the
   decision (F2).
3. Validate or remove unvalidated regime context metric fields/extra keys and
   enforce exact top-level/nested schemas, exact `str` decision type, and
   defensive copying (F3/F4).
4. Promote the Stage 3AZ strict-xfail regressions to direct passing tests and
   obtain a fresh independent re-audit before any evaluation authorization.

## Verification summary

- New Stage 3AZ independent suite: 152 collected; 144 passed, 8 strict xfailed
  (seeds `0`, `1`, `999` identical).
- Targeted Stage 3AZ/3AY/3AX/3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM suites:
  717 collected; 709 passed, 8 strict xfailed (seed `0`; prior 565 tests all
  passed).
- Full relevant Stage 3* suites excluding unrelated
  `test_stage3q_operational_invariants.py`: 775 collected; 767 passed,
  8 strict xfailed (seed `0`).
- Ruff check passed; Ruff format check passed (10 files); strict mypy passed
  (8 source files).
- Frozen hashes unchanged:
  - preregistration
    `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
  - evaluation config
    `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
  - candidate
    `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Excluded suite: `backend/tests/test_stage3q_operational_invariants.py` —
  unrelated Docker/PostgreSQL environment test pending local configuration
  mismatch (Settings port 5433 vs compose 5432), documented previously; no
  Stage 3 harness code involved. No Stage 3 test was skipped or weakened.
- No historical OHLCV rows accessed, no historical backtest/candidate
  evaluation run, quarantine and untouched-test periods untouched, only
  synthetic fixtures used.

## Non-authorization statement

- Historical evaluation authorized: **false**
- Development/validation evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Stage 3BA started: **false**
- Independent audit of the next remediation required: **true**
