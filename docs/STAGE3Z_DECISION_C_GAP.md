# Stage 3Z — Decision C: Missing-Bar Policy

## Option B (documented gap tolerance) — NOT READY FOR APPROVAL

The 14 known missing hourly bars remain missing. No synthetic or interpolated
candles are created. The gaps are explicitly represented in provenance and
reports. The data-integrity gate accepts only these known, documented gaps.
Any additional or unexpected gaps cause the experiment to fail closed.

### Technical conditions (not yet enforced)

1. Approved-gap allow-list with each of the 14 timestamps named explicitly.
2. Distinguish approved gap from newly introduced gap in preflight.
3. Resolve `passed = false` status (`passed_with_gaps` → acceptable or new flag).
4. Keep exact 14 timestamps visible in run provenance and reports.

Without these changes, Option B is BLOCKED. The current gate rejects every gap.

## Owner response options

- **C-strict**: Option A (no run until all 14 bars recovered).
- **C-subperiod**: Option C (contiguous gap-free sub-interval).
- **C-tolerance**: Option B (reviewed gap allow-list; not available today).
- **C-reject**: Do not proceed with any gap handling.

## Recommendation

Option A or Option C for the first experiment. Option B remains a future,
reviewed enhancement.

Status: OWNER DECISION REQUIRED.
