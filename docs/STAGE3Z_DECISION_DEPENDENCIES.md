# Stage 3Z — Decision Dependencies

## Dependency graph

```
A (Hypothesis approval)
  └─→ B (Hypothesis record creation)
        └─→ D (Registration-only authorization)
              └─→ E (Backtest execution authorization)

C (Missing-bar policy)
  └─→ D (Registration-only authorization)
  └─→ E (Backtest execution authorization)
```

## Independence rules

1. A, B, C, D, and E are **independent** decisions.
2. Approving one does **not** approve any other.
3. A reply that only says "approved" or "proceed" does **not** resolve them.
4. Each decision requires a separate, explicit owner response.

## Sequential requirements

| Decision | Requires | Does not require |
| --- | --- | --- |
| A | Nothing | — |
| B | A | C, D, E |
| C | Nothing | A, B, D, E |
| D | A, B, C | E |
| E | A, B, C, D | — |

## Notes

- B requires A because the hypothesis must be approved before a record is created.
- D requires A, B, and C because registration requires a valid hypothesis binding and an approved gap policy.
- E requires A, B, C, and D because execution requires registration.
- C is independent of A and B but is required for D and E.

Status: DOCUMENTED (for owner reference).
