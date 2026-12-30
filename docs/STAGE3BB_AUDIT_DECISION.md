# Stage 3BB — Independent Re-Audit Decision

## Decision

**FAIL — TRUST BOUNDARY OR MARKET-PRICE PROVENANCE UNSAFE**

## Interpretation

Stage 3BA correctly resolved STAGE3AZ-F1 (non-finite numeric rejection),
STAGE3AZ-F3 (regime-context validation), and most of STAGE3AZ-F4 (strict
schemas and immutability). The original STAGE3AZ-F2 mark-rewrite exploit is
also blocked: curve open-position marks are now bound to
`q6(quantity * candle.close)`, and authoritative candle sequences are
mandatory for both `validate_source_artifact` and `combine_period_results`.

However, the highest-priority audit question — whether authoritative candle
provenance is genuinely established — fails:

1. **HIGH — No independent candle trust anchor (3BB-1).** Validation checks
   only consistency between two caller-supplied objects: the artifact and the
   candle sequence. The artifact carries no dataset fingerprint, dataset
   SHA-256, file identity, or trusted fixture identity. Its
   `market_data_sha256` is a digest over the artifact's own
   `candle_closes`, recomputed from caller-supplied data, and is not
   self-authenticating. A caller who supplies a matching forged
   artifact/candle pair is accepted; a synthetic crash-bar pair flips
   `max_drawdown` above 0.40, G7 from PASS to FAIL, and changes the combined
   decision. The same gap exists in `combine_period_results`.
2. **MEDIUM — Only candle close is bound to artifact evidence (3BB-2).**
   `open`, `high`, `low`, and `volume` are checked only for internal OHLC
   validity/ordering. Mutating interior OHLC/volume or the entry/exit bar
   `open` is accepted.
3. **LOW — Report claim fields not revalidated (3BB-3).** `gates`,
   `gate_metrics`, and `decision_reason` are accepted without schema or
   derivation checks (for example `gates=None`, `gate_metrics={"forged": true}`
   validate). They are ignored by the derived validated result and combined
   gates, so they do not bypass a gate, but the strict-schema claim is
   incomplete.

Because PASS requires candle provenance to be independently verified rather
than self-reported, and mark-to-market values to be derived from authoritative
candle evidence, the decision is **FAIL**. No historical or
development/validation evaluation is authorized. No implementation or frozen
specification was modified by this audit; the required corrections must be
handled in a separate remediation stage followed by a fresh independent audit.

## Evidence reports

- `docs/STAGE3BB_INDEPENDENT_REAUDIT.md` — overview, baseline, verification
- `docs/STAGE3BB_NONFINITE_NUMERIC_AUDIT.md` — F1
- `docs/STAGE3BB_AUTHORITATIVE_CANDLE_PROVENANCE_AUDIT.md` — F2 provenance
- `docs/STAGE3BB_MARK_TO_MARKET_AND_DRAWDOWN_AUDIT.md` — F2 marks/drawdown/G7
- `docs/STAGE3BB_REGIME_CONTEXT_AUDIT.md` — F3
- `docs/STAGE3BB_SCHEMA_AND_IMMUTABILITY_AUDIT.md` — F4
- `docs/STAGE3BB_COMBINED_PERIOD_TRUST_AUDIT.md` — combined periods
- `docs/STAGE3BB_PREVIOUS_PROTECTIONS_AUDIT.md` — earlier protections
- `docs/STAGE3BB_FORBIDDEN_DATA_BOUNDARY_AUDIT.md` — data boundary
- `docs/research/stage3bb/independent_audit.json` — machine-readable manifest

## Required before evaluation authorization

1. Add an independent trusted identity for authoritative candles (pinned
   dataset SHA-256/fingerprint or trusted fixture identity verified
   out-of-band, or reconstruction from the authoritative frozen dataset within
   the permitted boundary) for `validate_source_artifact` and both periods of
   `combine_period_results`.
2. Bind full OHLCV identity (or explicitly define and enforce the exact
   price fields in the trust boundary, including execution bar opens).
3. Validate or reject `gates`, `gate_metrics`, and `decision_reason` against a
   recomputed gate table.
4. Re-run the four failing Stage 3BB expectation tests as direct passing tests,
   then obtain a fresh independent audit.

## Authorization status

- Historical evaluation authorized: **false**
- Development/validation evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Stage 3BC / evaluation stage started: **false**
