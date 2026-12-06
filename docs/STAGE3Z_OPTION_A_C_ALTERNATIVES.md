# Stage 3Z — Option A and C Alternatives

## Option A (strict completeness)

### Definition

No run until all 14 missing bars are recovered from an authoritative source.

### Properties

- Strictest claim: the measured interval is complete.
- No gate change required: existing gates already fail closed on gaps.
- Requires external data sourcing (out of scope for this stage).
- No synthetic or interpolated data.

### Status

RECOMMENDED for the strictest claim. Blocked on external data recovery.

## Option C (contiguous subperiod)

### Definition

Restrict the interval to a gap-free block within the proposed interval.

### Candidate subperiods

| Subperiod | Approx. bars | Approx. years |
| --- | --- | --- |
| [2021-09-29T09:00:00Z, 2023-03-24T12:00:00Z) | ~12,600 | ~1.5 |
| [2023-03-24T14:00:00Z, 2024-01-01T00:00:00Z) | ~6,600 | ~0.8 |

### Properties

- Zero implementation: existing gates pass on gap-free data.
- No gate change required.
- This is a D2 interval change (requires separate approval).
- Reduces the sample size and statistical power.

### Status

RECOMMENDED as a zero-implementation, fail-closed alternative.

## Comparison

| Criterion | Option A | Option C | Option B |
| --- | --- | --- | --- |
| Implementation required | Yes (external) | No | Yes (reviewed) |
| Gate change required | No | No | Yes |
| Sample size | Full | Reduced | Full |
| Gap-free | Yes | Yes | No |
| Status | Blocked (external) | Ready | Blocked (reviewed) |

Status: Options A and C are available alternatives; Option B is blocked.
