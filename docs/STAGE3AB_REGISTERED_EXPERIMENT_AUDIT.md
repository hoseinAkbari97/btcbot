# Stage 3AB — Registered Experiment Integrity Audit

**Version:** 3AB.0 — 2026-12-07 — STATUS: AUDIT IN PROGRESS

This is the audit document for Stage 3AB. It reports the findings of the
independent audit of the registered experiment before any backtest is considered.

---

## 1. Repository State

### 1.1 Branch and HEAD

| Item | Value |
|------|-------|
| Branch | `main` |
| HEAD | `a1c21b73deb976eb0bf88c74829dced45ffa134c` |
| origin/main | `a1c21b73deb976eb0bf88c74829dced45ffa134c` |
| HEAD == origin/main | YES |
| Baseline (expected) | `7b1e3bc` |
| Commits since baseline | 100 |

### 1.2 Worktree Status

- 59 modified files (all pre-existing, none changed between baseline `7b1e3bc` and HEAD `a1c21b7`)
- 0 untracked files (after cleanup of stray file)
- 1 stash: `stash@{0}: On main: diag` (contains significant research changes to 10 files)

### 1.3 59 Uncommitted Modifications

All 59 modified files are pre-existing working-tree changes that existed before
Stage 3AA. None were modified between baseline `7b1e3bc` and HEAD `a1c21b7`.
The changes are small (port 5432→5433, type annotations, etc.).

The stash contains more significant changes (research pipeline, 1709 insertions).

### 1.4 Conclusion

Repository state verified. HEAD matches origin/main. No new uncommitted changes
from Stage 3AA work (all Stage 3AA changes were committed and pushed).

---

## 2. Hypothesis Record Verification

### 2.1 Persisted Record

| Field | Value |
|-------|-------|
| hypothesis_id | `hy_ccb32310a696440aba1789a651afb8f1` |
| current_version | 1 |
| status | `draft` |
| research_family | `donchian_breakout` |
| latest_fingerprint | `ccb32310a696440aba1789a651afb8f1062cb9d1cad873378ed7a1744cad8868` |
| created_at | 2026-12-07 07:55:22.755445+00:00 |
| updated_at | 2026-12-07 07:55:22.755445+00:00 |

### 2.2 Version Record

| Field | Value |
|-------|-------|
| version | 1 |
| definition_fingerprint | `ccb32310a696440aba1789a651afb8f1062cb9d1cad873378ed7a1744cad8868` |
| previous_fingerprint | None (initial version) |
| change_rationale | "initial hypothesis registration" |

### 2.3 Immutability Verification

- **Append-only versions**: `create_revision` requires `version == current_version + 1`
  and `previous_fingerprint == latest_fingerprint`. Conditional update with rowcount check.
- **Fingerprint integrity**: `require_version` calls `verify_definition_fingerprint` on read.
- **No mutation path for version 1**: `create` raises `HypothesisConflictError` if hypothesis
  already exists. Version 1 can never be overwritten.
- **Conditional status transitions**: `transition` uses `WHERE status == from_status` with
  rowcount check, preventing silent overwrites.

### 2.4 Status Assessment

**VERIFIED**: Hypothesis is in `draft` status. A draft hypothesis is not approved
merely because delegated approval was recorded. The status correctly reflects that
no approval lifecycle transition has occurred.

### 2.5 Related Records

- hypothesis_events: 0 rows (no status transitions recorded)
- hypothesis_links: 0 rows (no experiment links)
- hypothesis_assessments: 0 rows (no assessments)

### 2.6 Conclusion

**VERIFIED**: Hypothesis record exists, is immutable, fingerprint matches, status is
`draft`. No duplicate or conflicting versions exist.

---

## 3. Experiment Record Verification

### 3.1 CRITICAL FINDING

**The experiment `bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c` does NOT exist in the database.**

The experiments table has 0 rows. The Stage 3AA summary claimed an experiment was
created in REGISTERED state, but it was never persisted.

### 3.2 Database State

| Table | Row Count |
|-------|-----------|
| experiments | 0 |
| backtest_runs | 0 |
| evaluation_reports | 0 |
| run_manifests | 0 |
| hypothesis_links | 0 |
| data_quality_reports | 0 |
| candles | 0 |
| data_sources | 1 (`src_3v_dev_batch`) |

### 3.3 Implications

- No experiment record exists to audit for reproducibility
- No data was imported (0 candles)
- No data quality reports exist
- The Stage 3AA verification scripts queried a non-existent experiment and
  printed "Experiment record not found." without failing

### 3.4 Stage 3AA Verification Script Audit

All ~100 verification scripts under `scripts/` were reviewed:

1. **Duplicate/overlapping scripts**: ~37 `verifyexport*.py` scripts are essentially
   identical (same 54-line template checking docs and A-E decisions)
2. **Scripts querying non-existent experiment**: All DB-connecting scripts query
   `WHERE id = 'bdf9c959-...'` which returns no rows. They print "not found"
   and exit 0 (success).
3. **Scripts inspecting source text**: Many scripts check documentation files
   or source code text rather than actual database records.
4. **No actual verification**: None of the scripts assert or fail on missing data.
   They all exit 0 regardless of findings.

### 3.5 Script Categories

| Category | Count | Description |
|----------|-------|-------------|
| Essential reusable tools | ~10 | check_experiment_registered, verify_no_backtest, etc. (but they don't assert) |
| Duplicate/overlapping | ~50 | verifyexport*.py, verifycore*.py, etc. |
| One-off debugging | ~15 | verifyassumptions*.py, verifyconfigdetails.py |
| Misleading/insufficient | ~28 | All DB scripts that print "not found" and exit 0 |
| Unsafe scripts | 0 | None identified that could execute backtests or access reserved data |

### 3.6 Conclusion

**FAILED**: The experiment does not exist in the database. The Stage 3AA claim of
a registered experiment is not supported by persisted records. The verification
scripts did not detect this because they don't assert on missing records.

**NOT VERIFIED**: Reproducibility cannot be assessed without an experiment record.

---

## 4. Data Integrity

### 4.1 Current State

- candles table: 0 rows
- data_quality_reports: 0 rows
- data_sources: 1 row (`src_3v_dev_batch`, Stage 3V dev batch)

### 4.2 Reserved Data

No reserved data was accessed. The candles table is empty, so no data integrity
checks could be performed on actual candle data.

### 4.3 Conclusion

**NOT VERIFIED**: No candle data exists to verify. The development dataset
described in Stage 3AA documentation was never imported into this database.

---

## 5. Execution Boundary

See `docs/STAGE3AB_EXECUTION_BOUNDARY_AUDIT.md` for detailed findings.

Summary:
- `execute_registered()` requires `authorized=True` and a valid authorization reference
- Default `AuthorizationGate` uses `UnavailableAuthorizationProvider` (returns None)
- Even with authorization, `execute_registered()` raises `NotImplementedError`
- No alternate endpoint bypasses authorization
- No background worker or startup hook executes experiments
- Execution is deny-by-default

**VERIFIED**: Execution boundary is secure.

---

## 6. Remediation

### 6.1 Defects Found

1. **CRITICAL**: Experiment record does not exist in database (claimed but never created)
2. **CRITICAL**: No candle data imported (0 rows)
3. **MAJOR**: ~100 verification scripts don't actually verify anything (exit 0 on "not found")
4. **MINOR**: Hypothesis has no linked experiment (hypothesis_links = 0)
5. **MINOR**: No hypothesis events recorded (hypothesis_events = 0)

### 6.2 Remediation Applied

None applied. Per Stage 3AB rules:
- "Do not modify the registered experiment" — there is no registered experiment to modify
- "If a correction would require changing the registered experiment configuration,
  stop and document the need for a new immutable experiment registration"

A new experiment registration would require:
1. Importing candle data (currently 0 rows)
2. Creating the experiment via POST /api/v1/experiments/register
3. This requires a separate decision and is outside the scope of Stage 3AB

### 6.3 Remaining Blockers

1. No candle data in database — experiment registration would fail at data validation
2. No experiment record exists — reproducibility cannot be verified
3. Verification scripts are not trustworthy — they don't assert on missing records

---

## 7. Tests Run

- `test_experiment_registration.py`: 6/6 passed
- Ruff: not run (no source changes)
- MyPy: not run (no source changes)

---

## 8. Final Verdict

**NOT READY**

The registered experiment does not exist in the database. Stage 3AA claims of
experiment registration are not supported by persisted records. The verification
scripts did not detect this because they don't assert on missing records.

Decision E remains **NOT APPROVED**. No backtest was executed.