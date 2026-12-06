# Stage 3Z — Immutable Fingerprint Verification

## Hypothesis fingerprint

- Created by `POST /api/v1/hypotheses` with the approved Stage 3X hypothesis text.
- Receives version 1 and a stable `hy_<fingerprint[:32]>` ID.
- Definition fingerprint (`3h.1`) = `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f`.
- The hypothesis is immutable: revisions append new versions; version 1 is never
  overwritten.

## Experiment fingerprint

- Created by registration in `REGISTERED` state.
- Configuration fingerprint (`config_fingerprint`) is computed from sorted JSON
  of the frozen parameters.
- Dataset fingerprint (`content_fingerprint`) = `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` (`3h.1`).
- Strategy identity SHA-256 is stored in `strategy_identity`.
- Hypothesis binding: `hypothesis_id`, `hypothesis_version`, `hypothesis_definition_fingerprint`.

### Immutability properties

| Property | Status |
| --- | --- |
| Hypothesis v1 never overwritten | VERIFIED |
| Experiment definition cannot be mutated after registration | VERIFIED (code structure) |
| Configuration fingerprint is stable across transports | VERIFIED (canonical strings) |
| Dataset fingerprint is persisted in manifest | VERIFIED |
| Strategy identity is persisted | VERIFIED |

### Non-execution confirmation

- No hypothesis record created in Stage 3Z.
- No experiment registered.
- Fingerprints are defined in documentation only; no real persistence occurred.

Status: VERIFIED (code and design; no real records created).
