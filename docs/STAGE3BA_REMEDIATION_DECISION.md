# Stage 3BA Remediation Decision

## Decision

PASS

## Interpretation

Stage 3BA remediates STAGE3AZ-F1, STAGE3AZ-F2, STAGE3AZ-F3, and
STAGE3AZ-F4 and satisfies the required implementation, regression,
verification, artifact, and documentation requirements. All three Stage 3AZ
strict xfails are promoted to passing direct tests; all prior Stage 3AX/3AY/
3AZ economic, configuration, trust-boundary, and forbidden-data protections
remain in force. The new exact schema/type and authoritative-candle bindings
reject the previous vulnerable acceptance cases while preserving valid
synthetic positive controls.

This decision is **not** authorization for historical evaluation,
development/validation evaluation, quarantine access, untouched-test access, or
production/DEMO/LIVE operation. A fresh independent re-audit of the Stage 3BA
re-frozen harness is required before any such authorization.

## Basis

- **F1:** complete exact-JSON finiteness pre-scan plus finite numeric checks
  across all report fields; the previous `NaN` acceptance cases now reject.
- **F2:** scenario evidence v2 carries canonical `candle_closes` and
  `market_data_sha256`; curve marks are bound to `q(quantity * candle.close)`;
  event signal closes and benchmark references are bound; authoritative
  candles are validated/threaded through `validate_source_artifact`,
  `combine_period_results`, and the authorized two-period entry point.
  Artifact-only external provenance limitation is explicitly documented.
- **F3:** exact regime schema, restricted group names, derived metric/group
  reconciliation, detached deep copy, and authoritative-candle recomputation
  reject forged/arbitrary/`NaN` regime context reports.
- **F4:** exact top-level and nested schemas, exact built-in types including
  exact `str` decision, rejection of extra/missing keys, derived folds/daily
  curve/trade report checks, detached validated data, and frozen
  `ValidatedSourceArtifact`.
- **Verification:** dedicated Stage 3BA suite `DED_SUMMARY`; targeted required
  suites `TARGET_SUMMARY`; full relevant Stage 3* excluding Stage 3Q
  `FULL_SUMMARY`; Ruff check/format and strict mypy passed; frozen hashes
  unchanged; all fixtures synthetic and single-worker.
- **Preserved frozen identity:** Stage 3AP preregistration SHA-256
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`,
  frozen evaluation configuration hash
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`,
  and Stage 3AQ candidate SHA-256
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
  remain unchanged. No strategy or economic assumption changed.

## Residual limitation carried forward transparently

Artifact-only calls that supply no authoritative candles validate internal
consistency and digest integrity of embedded close evidence, but cannot prove
those closes came from an external market-data source. The authorized harness
path binds externally loaded candles into validation/combination and closes
that gap for evaluation entry points; this is documented in
`docs/STAGE3BA_F2_MARKET_PRICE_PROVENANCE.md` and
`docs/STAGE3BA_TRUST_BOUNDARY_TRACEABILITY.md`.

## Authorization status

- Historical evaluation authorized: **false**
- Development/validation evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Fresh independent re-audit of Stage 3BA harness required next: **true**

## Explicit data-access statement

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical performance metrics calculated: **none**
- Development/validation backtests run: **0**
- Quarantine accessed: **false**
- Untouched-test period accessed: **false**
- Docker/DB/production/DEMO/LIVE modified: **false**
- Synthetic deterministic fixtures only: **true**
