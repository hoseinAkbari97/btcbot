# Stage 3AS — Freeze Decision

**Date:** 2026-12-20  
**Stage:** 3AS  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Frozen authority:** `docs/research/stage3ap/preregistration.json`  
**Preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`

## Final decision

**PASS — HARNESS FROZEN; READY FOR INDEPENDENT HARNESS AUDIT**

This is the only Stage 3AS disposition. It authorizes independent harness audit
only; it does **not** authorize historical evaluation or Stage 3AT.

## Frozen implementation and artifacts

| Artifact | Hash / commit |
|---|---|
| Stage 3AS implementation commit | `7b146bd7bf372db2dcf84ae08aba44cd9238e736` |
| Base Stage 3AR audit commit | `b08516d5bfee9591f65fa395e4553abc65f514dc` |
| Stage 3AQ implementation commit | `f99bff43bee7906aaae047034a1a2745553fd0a6` |
| Stage 3AQ audit correction commits | `8d91f2fede5ffd4f8cbcb343e901e3bc882bdaba`, `ed402ef0caf38aff981fa1af759eb1a71498a211` |
| Stage 3AR test commits | `b17f259c6c425593b17c781c70e756d81a043366`, `fc5411fab792f340d7eaa1290f5717596a685907` |
| Evaluation configuration hash | `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510` |
| Harness manifest SHA-256 | `be42e50e5277dcc91f56ade330e15361bdb1c5c5e78c5cd10d85e5b7f2a61151` |

Frozen Stage 3AS source and test hashes are recorded in
`docs/research/stage3as/harness_manifest.json` and
`docs/research/stage3as/SHA256SUMS`.

## Freeze verification summary

- Stage 3AS suite: 68 passed, including independent expectations and synthetic
  target-exit and gap-through-stop fixtures.
- Combined Stage 3AS + Stage 3AQ + Stage 3AR suite: 132 passed.
- Protected Stage 3AL + Stage 3AM suite: 61 passed.
- Determinism: Stage 3AS suite passed under `PYTHONHASHSEED=1` and `999`.
- Ruff format/check: clean; mypy: no issues in 7 source files.
- Single-worker maximum RSS during combined tests: 78,688 KiB, within the
  <=4 GB target and <=6 GB hard cap.
- Protected Stage 3AP/3AL/3AM/3AQ/3AR artifacts and dataset files unchanged
  relative to `b08516d5bfee9591f65fa395e4553abc65f514dc`.
- No quarantine or untouched-test access; no historical OHLCV rows loaded,
  inspected, or evaluated; no historical performance evaluation performed.
- Dataset identity verified by byte SHA-256
  `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` and
  frozen metadata fingerprint `eceb7971a62d7101` (12,414 bars, zero gaps) without
  parsing historical rows.
- No Docker build, dependency change, production/DEMO/LIVE registration, or
  database/dataset mutation.

## Authorization state after freeze

| Activity | Authorized? |
|---|---|
| Independent harness audit | Yes |
| Historical development/validation evaluation | No — requires separate Stage 3AT authorization |
| Quarantine access | No |
| Untouched-test access | No |
| Candidate revision/optimization | No |
| DEMO or LIVE deployment | No |

Stage 3AT has not started. The next permitted step is an independent audit of
this frozen harness.
