# Stage 3Z — Checklist for Decision D

## Registration-only authorization checklist

Before approving decision D, the owner should verify:

- [ ] Decisions A, B, and C have all been explicitly approved.
- [ ] Hypothesis binding is valid (hypothesis_id, version, fingerprint).
- [ ] Interval policy is validated ([2021-01-01, 2024-01-01) range).
- [ ] Source/ingestion identity is valid (source enabled, report passed, fingerprint,
      version).
- [ ] Candle selection passes all gates (max_candles, duplicates, order, gaps,
      warm-up, duplicates).
- [ ] Preflight passes all data quality gates.
- [ ] Strategy registration is valid (registered name, capabilities).
- [ ] `execute_registered()` is deny-by-default.
- [ ] Registration is idempotent on retry.
- [ ] The persisted record has status=REGISTERED.
- [ ] `backtest_run_id = None` and `evaluation_report_id = None`.

## Owner response options

- [ ] D1: Approve registration-only as implemented.
- [ ] D2: Require changes (changes: ______).
- [ ] D3: Reject (remove the capability).

Status: CHECKLIST COMPLETE.
