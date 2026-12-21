# Stage 3AW Re-freeze Decision

## Decision

**PASS — ALL FIVE STAGE 3AV FINDINGS RESOLVED; HARNESS RE-FROZEN FOR INDEPENDENT RE-AUDIT**

This decision does not authorize historical evaluation, development/validation
backtests, quarantine access, untouched-test access, or Stage 3AX.  A fresh
independent re-audit of the re-frozen harness is required next.

## Basis

All five Stage 3AV findings are resolved at the trust-boundary layer and their
strict xfail regressions now pass:

- **A1/A2** — exact-type, module-level frozen configuration validation with
  complete embedded artifact configuration reconstruction and comparison;
  forged subclasses are rejected without invoking overridden methods, and
  tampered embedded fields are rejected despite copied hashes.
- **B1** — canonical semantic trade identity using exact Decimal arithmetic,
  canonical UTC timestamps, and explicit categorical rules; duplicate and
  conflicting records are rejected before counts.
- **B2** — period membership derived solely from frozen Stage 3AP split
  boundaries and canonical entry timestamps; fabricated split metadata and
  forbidden labels are rejected.
- **B3** — full execution-event lifecycle reconciliation against every
  completed trade; skipped/unfilled orders cannot become trades; missing,
  duplicate, mismatched, unordered, or reused fills are rejected.

The unified pipeline order is enforced: validate frozen config → artifact
schema/provenance → canonicalize trades/events → reject duplicate/conflicting
records → derive frozen period membership → reconcile events/trades → derive
counts → gates → reports.

## Test evidence

- Stage 3AW adversarial suite: **46 passed**
- Stage 3AS/3AT/3AU/3AV/3AW suites: **225 passed** under `PYTHONHASHSEED=1`
  and **225 passed** under `PYTHONHASHSEED=999`
- Full Stage 3* suites (excluding unrelated local-environment Stage 3Q
  postgres port test): **408 passed** under `PYTHONHASHSEED=0`
- Ruff check/format and strict mypy: **pass**

## Frozen provenance preserved

- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Frozen configuration hash (unchanged):
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Stage 3AQ candidate SHA-256 (unchanged):
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Stage 3AS implementation commit:
  `7b146bd7bf372db2dcf84ae08aba44cd9238e736`
- Stage 3AS original freeze commit:
  `ef9db63516cd96375f5b18ee834101e86b43a728`
- Stage 3AT audit commit:
  `95542c970fd76fecc9c5d7a9cf249af2d1928149`
- Stage 3AU remediation final commit:
  `9b48df87479eaf1a1c9334dac41ef904409d277b`
- Stage 3AV audit commit:
  `398238e45633b672e9a0fb5101f309fd221dec36`

Corrected source, test, documentation, and manifest hashes are recorded in
`docs/research/stage3aw/remediation_manifest.json` and
`docs/research/stage3aw/SHA256SUMS`.

## Historical record preservation

- Stage 3AP preregistration, Stage 3AQ candidate, Stage 3AR audit, Stage 3AS
  freeze history, and Stage 3AT/3AU/3AV documentation and audit JSON remain
  unchanged.  Stage 3AV's audit JSON and checksums still record its conditional
  pass and the five findings that Stage 3AW has now remediated.
- The Stage 3AT test was updated only to reference the re-frozen Stage 3AW
  source hashes and valid frozen-window synthetic fixtures; its original hash
  remains recorded in Stage 3AT history and Stage 3AV audit.
- Stage 3AV test residual strict-xfail markers were promoted to direct passing
  assertions; the original Stage 3AV test hash remains recorded in Stage 3AV
  history.

## Authorization status

- Historical evaluation authorized: **false**
- Development/validation evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Stage 3AX started: **false**
- Independent re-audit of re-frozen harness: **required next**

## Explicit data-access statement

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical performance metrics calculated: **none**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Datasets/database/volumes/services/production/DEMO/LIVE modified: **false**
- Docker builds performed: **false**
- Workers: **1**
- Synthetic data only: **true**
