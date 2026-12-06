# Stage 3Z — Manifest Provenance Verification

## Manifest record

`service._manifest_record()` builds a manifest from the selection, policy,
preflight, and strategy identity. The manifest includes:

- `max_candles`: the configured candle limit.
- `warmup_bars`: the configured warm-up prefix.
- `warmup_count`: number of warm-up bars consumed.
- `evaluation_count`: number of measured-interval bars consumed.
- `expected_total_count`: expected total bars.
- `observed_total_count`: observed total bars (including warm-up).
- First and last open time.
- Duplicate count.
- Consumed fingerprint (canonical).

## Provenance guarantees

1. The manifest records the exact consumed population.
2. The manifest includes the strategy source identity SHA-256.
3. The manifest includes the dataset fingerprint.
4. The manifest includes the hypothesis binding (if provided).
5. The manifest is immutable after registration.

## Verification

- Code exists: `service._manifest_record()` builds the manifest.
- Manifest fields are populated from real selection/policy/preflight data.
- No real manifest has been generated (no real experiment registered).

Status: CODE EXISTS — not tested against real record (no real registration).
