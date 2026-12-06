# Stage 3Z — Checklist for Decision C

## Missing-bar policy checklist

Before approving decision C, the owner should verify:

- [ ] The 14 documented missing hourly bars are exactly as listed in
      `docs/STAGE3Z_MISSING_BARS.md`.
- [ ] No synthetic or interpolated candles are created.
- [ ] The gaps are explicitly represented in provenance and reports.
- [ ] The data-integrity gate accepts only these known, documented gaps.
- [ ] Any additional or unexpected gaps cause the experiment to fail closed.
- [ ] Option B technical conditions are either:
      - [ ] Satisfied (approved-gap allow-list in place), OR
      - [ ] Rejected (use Option A or C instead).
- [ ] The strategy and engine behave safely across the documented gaps.

## Owner response options

- [ ] C-strict: Option A (no run until all 14 bars recovered).
- [ ] C-subperiod: Option C (contiguous gap-free sub-interval).
- [ ] C-tolerance: Option B (reviewed gap allow-list; not available today).
- [ ] C-reject: Do not proceed with any gap handling.

Status: CHECKLIST COMPLETE.
