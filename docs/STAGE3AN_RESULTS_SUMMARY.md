# Stage 3AN — Results Summary

**Date:** 2026-12-16  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (frozen Stage 3AL, spec v1.0.0 + v1.0.1)  
**Harness:** frozen Stage 3AM (`56dcc3d`, `b832c1a`)  
**Periods evaluated:** Development (2021-01-01 → 2023-01-01), Validation (2023-01-01 → 2024-01-01)  
**Quarantine (2024H1) and untouched test (2024-07-01 → 2026-09-01) performance:** **NOT EVALUATED**

## Headline results (base cost, 50 bp round trip)

| Metric | Development | Validation |
|---|---:|---:|
| Initial / final equity | 1000 → 925.369330 | 1000 → 1265.381496 |
| Gross return (before costs) | -3.35% | +29.76% |
| Net return | **-7.46%** | **+26.54%** |
| CAGR | -3.81% | +26.56% |
| Max drawdown | 10.25% | 5.46% |
| Sharpe / Sortino / Calmar | -0.445 / -0.629 / -0.371 | 2.115 / 4.203 / 4.869 |
| Round trips (wins/losses) | 32 (9/23) | 13 (6/7) |
| Win rate | 28.13% | 46.15% |
| Avg holding | 126.9 h | 208.9 h |
| Avg net PnL / trade | -2.332208 | +20.413961 |
| Gross expectancy (bp) | **-32.83** | **+496.40** |
| Gross expectancy 95% CI (bp) | [-227.00, +185.85] | [+86.39, +1041.68] |
| Net expectancy (R) | **-0.2309** | **+1.9231** |
| Net expectancy 95% CI (R) | [-0.6429, +0.2140] | [+0.2162, +4.2342] |
| Avg exposure / turnover | 6.16% / 4.13x | 15.08% / 6.30x |
| Total execution costs | 41.146390 (4.11% of initial) | 32.171067 (3.22% of initial) |
| Cost as % of gross profit | n/a (gross negative) | 10.81% |
| Top-1 / top-3 gross-win concentration | 39.41% / 71.37% | 41.88% / 79.36% |
| Max losing streak | 6 | 3 |
| 4-fold stability | FAIL (1/4 positive) | PASS (3/4; max share 61.07%) |

Conservation/monotonicity: net return decreases monotonically from optimistic
(34 bp) to base (50 bp) to conservative (96 bp) in both periods.

## Cost scenario summary

| Period | Scenario | Final equity | Net return | Gross expectancy (bp) | Net expectancy (R) |
|---|---|---:|---:|---:|---:|
| Development | Optimistic 34 bp | 934.383630 | -6.56% | -37.35 | -0.2006 |
| Development | Base 50 bp | 925.369330 | -7.46% | -32.83 | -0.2309 |
| Development | Conservative 96 bp | 874.154437 | -12.58% | -49.77 | -0.3844 |
| Validation | Optimistic 34 bp | 1273.993142 | +27.40% | +493.10 | +1.9771 |
| Validation | Base 50 bp | 1265.381496 | +26.54% | +496.40 | +1.9231 |
| Validation | Conservative 96 bp | 1240.967481 | +24.10% | +505.84 | +1.7684 |

Cost decomposition (base): development fees 21.396148, spread 8.229267,
slippage 8.229267, impact 3.291707 (total 41.146390); validation fees 16.728733,
spread 6.434306, slippage 6.434306, impact 2.573722 (total 32.171067).

## Benchmarks (base cost)

| Benchmark | Development | Validation |
|---|---:|---:|
| Cash | 0.00% | 0.00% |
| Full BTC buy-and-hold | -43.09% | +154.34% |
| Exposure-matched BTC buy-and-hold | -2.65% | +23.27% |
| Candidate | -7.46% | +26.54% |
| Candidate vs cash | -7.46 pp | +26.54 pp |
| Candidate vs full B&H | +35.63 pp | -127.80 pp |
| Candidate vs exposure-matched B&H | **-4.81 pp** | **+3.26 pp** |

Development underperforms cash and the exposure-matched benchmark. Validation
beats exposure-matched buy-and-hold narrowly (+3.26 pp) but is far below fully
invested buy-and-hold, with much lower average exposure (15.08%).

## Frozen acceptance criteria outcome

- **Development:** FAIL — G3, G4, G5, G6, G9, G12 hard failures; gross edge
  negative and net return negative under all cost scenarios. Trade count (32)
  meets G2.
- **Validation:** INCONCLUSIVE — 13 trades < 15 (G2); conservative-cost G10
  block/cluster disagreement; very high concentration (top-3 79.36% of gross
  wins); positive point estimates are not backed by sufficient independent
  evidence.
- **G8 audit note:** frozen harness reports `risk_limits_ok=False` in validation
  because it compares notional to 50% of fixed initial equity; the ledger shows
  candidate exposure <= 49.9998% of equity at signal and effective risk <=
  0.9988%. Recorded as an open harness finding; harness not modified.
- **G1, G7, G11, G13:** pass in both periods. G14 identities reproduce (one
  3-micro-USDT quantization residual over 32 trades in development optimistic).

Development and validation disagree in sign, so robustness is not demonstrated.

## Reproducibility

- Dataset SHA-256: `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa`
- Dataset fingerprint: `eceb7971a62d7101`
- Candidate implementation commits: `6df5c79`, `8e78904`
- Harness freeze commits: `56dcc3d`, `b832c1a`
- Harness config SHA-256: `db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c`
- Statistical seeds: `20240101` (10,000 resamples, quarterly trade clusters,
  28-day block with 14/56-day sensitivity)
- Two full independent runs produced identical trade ledgers and deterministic
  metrics.

## Artifacts

Machine-readable:

- `docs/research/stage3an/development_results.json`
- `docs/research/stage3an/validation_results.json`
- `docs/research/stage3an/combined_summary.json`

Visualizations (base cost):

- `docs/research/stage3an/development_equity_drawdown.svg`
- `docs/research/stage3an/validation_equity_drawdown.svg`

Reports:

- `docs/STAGE3AN_DEVELOPMENT_VALIDATION_REPORT.md`
- `docs/STAGE3AN_INDEPENDENT_AUDIT.md`
- `docs/STAGE3AN_RESULTS_SUMMARY.md`

## Final decision

**REJECT CANDIDATE**

Not an authorization for independent review promotion, quarantine evaluation, or
untouched test evaluation. The quarantine and untouched test periods remain
completely unused. Candidate and harness remain frozen and unchanged. Wait for
explicit authorization before any further stage.
