# Stage 3AC — Verification Results

**Version:** 3AC.0 — 2026-12-07

## 1. Tests run

- `backend/tests/test_experiment_registration.py` + `test_experiment_data_integrity.py`: 16 passed.
- `scripts/verify_stage3ac.py`: FAILED (1 failure: expected 1 registered experiment, found 0).
- Exit code of verification script: 1 (nonzero, as required).

## 2. Verification script behavior

`scripts/verify_stage3ac.py`:
- Asserts migration revision `20261206_0013`.
- Asserts exactly one hypothesis with correct ID/version/status/fingerprint.
- Asserts exactly one registered experiment (fails nonzero when missing).
- Asserts zero rows in `backtest_runs`, `evaluation_reports`, `run_manifests`,
  `validation_plans`, `validation_folds`.
- Asserts 30634 development candles, correct first/max open time, no reserved data.
- Asserts 7 gaps / 14 missing bars.
- Asserts a dataset_file source exists.

## 3. Misleading scripts removed

- Removed 37 duplicate `scripts/verifyexport*.py` files (identical template, exit 0 on
  "not found"). Remaining scripts are not assumed trustworthy; the new suite is the
  authoritative one.

## 4. Database-level facts

- Hypothesis: present, immutable, draft.
- Experiment: absent (0 rows).
- Backtest runs: 0.
- Evaluation reports: 0.
- Run manifests: 0.
- Validation runs: 0.
- Reserved data accessed: 0.
- Candles: 30634 development-only.

## 5. Execution boundary

- `execute_registered()` remains deny-by-default.
- No backtest/evaluation/validation executed during this stage.
