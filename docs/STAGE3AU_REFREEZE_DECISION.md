# Stage 3AU Re-freeze Decision

## Decision

**PASS — ALL STAGE 3AT FINDINGS RESOLVED; HARNESS RE-FROZEN FOR INDEPENDENT RE-AUDIT**

This decision does not authorize historical development/validation evaluation,
quarantine access, untouched-test access, or any backtest. Stage 3AV is not
started.

## Re-freeze basis

The corrected Stage 3AS evaluation harness resolves all three blocking Stage 3AT
findings:

1. Frozen evaluation configuration identity is enforced at every public
   evaluation entry point and lower-level configuration-aware helper; modified
   configuration is rejected before historical row access.
2. Caller-supplied sample-size overrides are removed from public evaluation
   APIs; G2 sample counts derive exclusively from actual validated trade
   artifacts and entry timestamps.
3. The dataset loader incrementally scans and skips forbidden/out-of-range rows
   without parsing or validating their OHLCV values, while authorized rows are
   parsed and validated normally.

All regression and existing relevant tests pass with a single worker, including
hash-seed determinism checks and static analysis.

## Frozen provenance

- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Stage 3AS implementation commit:
  `7b146bd7bf372db2dcf84ae08aba44cd9238e736`
- Stage 3AS original freeze commit:
  `ef9db63516cd96375f5b18ee834101e86b43a728`
- Stage 3AT independent audit commit:
  `95542c970fd76fecc9c5d7a9cf249af2d1928149`
- Frozen configuration hash (unchanged):
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Stage 3AQ candidate SHA-256 (unchanged):
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Stage 3AR audit SHA-256 (unchanged):
  `5b7e4fbeae5ab420dbc5fbb7e9b589c0a30adf1462dd604602e0cea45189343a`

Corrected source, test, and documentation hashes are recorded in
`docs/research/stage3au/remediation_manifest.json` and
`docs/research/stage3au/SHA256SUMS`.

## Historical record preservation

- `docs/research/stage3at/independent_audit.json` and all Stage 3AT audit
  documents/checksums are unchanged; their original hashes remain in
  `docs/research/stage3at/SHA256SUMS`.
- `backend/tests/test_stage3at_independent_audit.py` was updated only to
  promote the three finding xfail expectations to remediated-behavior
  assertions and to point the authoritative hash check at the Stage 3AU
  re-frozen harness. Its Stage 3AT original hash remains recorded in the Stage
  3AT checksum file and audit manifest history.
- `docs/research/stage3as/SHA256SUMS` and manifest remain the historical Stage
  3AS freeze records. Corrected Stage 3AS harness files intentionally differ
  from that historical freeze and are superseded by the Stage 3AU manifest and
  checksums.

## Authorization status

- Historical evaluation authorized: **false**
- Development/validation evaluation authorized: **false**
- Quarantine access authorized: **false**
- Untouched-test access authorized: **false**
- Independent re-audit of re-frozen harness: **required next**

## Explicit data-access statement

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical performance metrics calculated: **none**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Datasets/database/services modified: **false**
