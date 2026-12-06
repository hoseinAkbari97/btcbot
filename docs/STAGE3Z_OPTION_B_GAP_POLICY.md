# Stage 3Z — Option B Gap Policy Detailed Analysis

## Option B: documented gap tolerance

### Definition

The 14 known missing hourly bars remain missing. No synthetic or interpolated
candles are created. The gaps are explicitly represented in provenance and
reports. The data-integrity gate accepts only these known, documented gaps.
Any additional or unexpected gaps cause the experiment to fail closed.

### Technical conditions

1. The 14 documented gaps remain visible in run provenance and reports.
2. No candle is filled, interpolated, or forward-filled.
3. The Donchian strategy and engine behave safely across the documented gaps
   (index-based; gaps do not crash the engine; the equity curve has fewer
   points; `sample_span_seconds` spans gaps as elapsed wall-clock time).
4. Any gap not on the documented 14-list causes the preflight to fail with
   `no_missing_intervals`.

### Current status: NOT READY FOR APPROVAL

The current fail-closed gate rejects **every** gap (`no_missing_intervals` in
`run_preflight`) and requires `report.passed` to be true
(`resolve_ingestion_identity`). To implement Option B safely, a reviewed change
would be needed to:

1. Add an approved-gap allow-list to the ingestion report or policy, with each
   of the 14 timestamps named explicitly.
2. Distinguish an approved gap from a newly introduced gap in the preflight
   (reject any gap not on the allow-list).
3. Resolve the `passed = false` status (either promote `passed_with_gaps` to an
   acceptable status or add a separate `gaps_approved` flag).
4. Keep the exact 14 timestamps visible in run provenance and reports.

Without those changes, permissive gap handling would accept arbitrary gaps,
which the stage explicitly forbids.

### Recommendation

Option B remains a future, reviewed enhancement. For the first experiment,
the owner should choose Option A (strict completeness, blocks until all 14
bars recovered) or Option C (contiguous gap-free sub-interval, zero
implementation, fail-closed).

Status: BLOCKED — requires reviewed implementation change before approval.
