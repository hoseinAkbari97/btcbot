# Stage 3Z — Checklist for Decision A

## Hypothesis approval checklist

Before approving decision A, the owner should verify:

- [ ] The hypothesis statement is exactly as proposed (no modifications).
- [ ] The market is BTCUSDT.
- [ ] The parameters are: lookback=20, exit_lookback=10, stop_fraction="0.02",
      target_multiple="2", risk_fraction="0.01".
- [ ] The null hypothesis is: mean net R <= 0 after costs.
- [ ] The primary metric is: mean net R per closed trade after all configured costs.
- [ ] The falsification conditions are: mean net R <= 0, break-even cost multiplier
      <= 1.0, trade count below interpretability floor (proposed 30),
      reconciliation failure, or provenance failure.
- [ ] The hypothesis does not imply that the strategy is profitable before evidence.
- [ ] The market substitution from BTC/IRT to BTCUSDT is acknowledged.

## Owner response

- [ ] APPROVE
- [ ] REJECT
- [ ] NEEDS REVISION (changes: ______)

Status: CHECKLIST COMPLETE.
