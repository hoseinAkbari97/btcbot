# Stage 3AI — Independent Audit of the Stage 3AH Negative Result

**Status: COMPLETED — AUDIT PASSED, NO ACCOUNTING BUG**

**Audited stage:** Stage 3AH (`docs/STAGE3AH_HISTORICAL_VALIDATION.md`)  
**Audited commit:** `539b94d` (`main`, clean tree at audit start)  
**Audit date:** 2026-12-14  
**Audit script:** `backend/scripts/run_stage3ai_audit.py`  
**Audit artifact:** `docs/research/stage3ai/stage3ai_audit.json`  
**Dataset:** source `40170187-3205-4609-819e-4b02ad467a7c`; BTCUSDT 1h; 30,634 rows;
2021-01-01 00:00 → 2024-06-30 23:00 UTC; fingerprint `7642d3cfb5c602f2`  
**Mode:** DEMO research only. LIVE disabled. No leverage, futures, shorting,
ML, GA, parameter search or DEMO-state mutation.

**Evidence tags used below:** **[V]** verified by re-running the harness and
re-deriving the value from the trade ledger; **[H]** hypothesis or
interpretation not proven by this audit; **[R]** recommendation.

---

## 0. Verdict in one paragraph

**[V] The Stage 3AH numbers are correct.** Re-running the unchanged harness
reproduces every headline return, cost total, trade count and metric exactly,
and every trade-level accounting identity holds to floating-point precision.
**[V] No accounting bug was found.** The one defect is a *reporting-label*
error: the 3AH table calls the sizing input "1% risk per trade", but the 50%
exposure budget halves it, so the realised risk is ≈0.5% of equity per trade.
That makes the backtest more conservative than labelled; it does not change any
reported P&L. **[V] The economic cause is not a mystery and not a tail event:**
the strategies' gross edge is only **+2 to +4 basis points of notional per round
trip** (and negative for MA trend), while the frozen round-trip friction is
**≈62 bp of notional**. Costs are therefore 15–30× the gross edge, and turnover
repeats that loss 157–448 times a year. **[V] The conclusion survives every
reasonable benchmark and cost check:** all three strategies lose money in every
split except one validation cell, even at the *low* cost scenario, and none has
a positive risk-adjusted return on the full interval or the untouched test split.
**[R] Do not promote, do not tune, do not add
size.** The next stage should be a pre-registered cost-feasibility gate plus one
lower-turnover hypothesis, not a search for parameters that rescue this sample.

---

## 1. What was audited and how

The audit deliberately did **not** trust `stage3ah_summary.json`. It re-ran the
same orchestration (`run_production_strategy`, `run_buy_and_hold`,
`ExecutionAssumptions`, the same source and splits) and then recomputed the
result from the individual `Trade` records and the bar-by-bar equity curve.

For every period and every strategy/benchmark the script records:

1. **Engine summary** — what `summarize_run` reports (the 3AH path).
2. **Independent recomputation** — return, CAGR, annualised volatility, Sharpe,
   Sortino, max drawdown, Calmar and exposure computed from `run.equity_curve`
   alone, then compared field-by-field with the engine summary.
3. **Accounting checks** — `final = initial + Σ net`,
   `Σ net = Σ gross − fees − spread − slippage`, the 0.25%-per-leg fee on each
   leg's notional, and the 6 bp-per-side concession.
4. **Execution checks** — fill at the next bar's open plus 6 bp, entry bar
   strictly after the signal bar, no overlapping positions, no rejected
   signals, no risk violations, end-of-data liquidation counted.
5. **Behaviour** — exit reasons, MFE/MAE, holding time, concentration and
   streaks.
6. **Cost decomposition** — per strategy and per unit of notional.
7. **Cost scenarios** — the four frozen 3AH scenarios plus a venue-justified
   Nobitex USDT base-tier taker scenario.

The audit ran as a single process, one worker, against the pinned PostgreSQL
source only. No Docker image was built, no other container was started, and no
DEMO bot, position, order or portfolio was read or written.

---

## 2. Independent reconciliation

### 2.1 Headline reproduction

Every 3AH headline number reproduces exactly from the re-run trade ledger.
`metrics_match=True` for all 16 period × strategy/benchmark combinations
(full-period values shown):

| Strategy | Net | Gross | CAGR | Ann. vol | Sharpe | Sortino | Max DD | Calmar | Exposure | Trades | Recompute match |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| Donchian | −55.55% | +4.13% | −20.70% | 8.21% | −2.784 | −1.707 | −56.64% | −0.365 | 36.93% | 548 | yes |
| MA trend | −91.51% | −5.05% | −50.62% | 10.88% | −6.428 | −4.661 | −91.85% | −0.551 | 48.81% | 1,565 | yes |
| Mean reversion | −73.94% | +2.55% | −31.93% | 11.19% | −3.379 | −2.143 | −74.84% | −0.427 | 44.45% | 946 | yes |
| Buy & hold | +115.15% | +116.13% | +24.50% | 64.68% | +0.662 | +0.658 | −77.20% | +0.317 | 99.99% | 1 | yes |

The same match holds for development, validation and test. There is no silent
drift between the published summary and the underlying ledger.

### 2.2 Accounting identities

All four checked identities pass for all 16 combinations:

| Check | Result |
|---|---|
| `final_equity = initial_capital + Σ net_pnl` | exact (< 1e−9) everywhere |
| `Σ net_pnl = Σ gross_pnl − fees − spread − slippage` | exact (< 1e−9) everywhere |
| Fee = 0.25% × entry-notional + 0.25% × exit-notional | 0 errors, 0 mismatches |
| Spread + slippage = 6 bp × (entry + exit notional) | 0 errors outside one price tick |

The last row is tolerance-based only because prices are rounded to the venue
price quantum; the two-sided concession differs by at most a fraction of a tick
(≤ 0.05 USDT over a whole run). There is **no double counting**: the fee is a
separate cash charge, and spread/slippage are recovered from the fill
concession, so the decomposition is an exact partition of `gross − net`.

### 2.3 Execution integrity

| Check | All periods, all runs |
|---|---|
| Entry price = next bar open × (1 + 1 bp + 5 bp) | 0 errors |
| Entry bar strictly after the signal bar (1-bar latency) | 0 errors / 6,123 latency checks |
| Overlapping positions | 0 |
| Rejected signals | 0 |
| Risk-rule violations | 0 |
| Positions held to the final bar and liquidated | 1 per run where a position was open |

Buy-and-hold enters at 2021-01-01 01:00:00 (the open after the first signal
bar) and exits at the final close; it is charged exactly two legs. Nothing is
dropped at the end of the series.

### 2.4 The one defect: a label, not an account

**[V] The report's "Risk per trade = 1% of current equity" is not what the
engine does.** In `BacktestEngine._size_for`, the risk amount is
`budget × risk_fraction`, where `budget = min(cash, 0.50 × equity)` because the
50% portfolio-exposure cap is applied to the sizing budget *before* the 1%
request. With a 2% stop:

```
risk_amount = 0.50 × equity × 0.01 = 0.005 × equity
notional    = risk_amount / 0.02 = 0.25 × equity
```

The ledger confirms it: average `risk_fraction = 0.500%` and average
`capital_fraction = 25.0%` for all three strategies. The configured input is
1%, the **realised risk is ≈0.5%**, and the notional is ≈25%. This is a
documentation/semantics error, not an accounting error: P&L, costs and
identities are unaffected. Its direction is *conservative* — doubling the size
would roughly double the absolute losses. The Stage 3AH table has been given an
explicit "configured vs effective" correction; no result was changed.

**No other discrepancy was found.** In particular, the strategy parameters,
fills, fees, spread, slippage, liquidation, Sharpe/Sortino/CAGR/MDD formulas
and the bootstrap of mean net R all reproduce.

---

## 3. Per-strategy cost decomposition

Full interval, 1,000 USDT initial capital **[V]**:

| Strategy | Trades | Fees | Spread | Slippage | Total cost | % of initial | Fee share | Avg cost/trade | Entry notional | Turnover (2-sided) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Donchian | 548 | 481.34 | 19.25 | 96.27 | **596.86** | 59.69% | 80.65% | 1.089 | 96,306 | 192.54× |
| MA trend | 1,565 | 697.32 | 27.89 | 139.46 | **864.68** | 86.47% | 80.65% | 0.553 | 139,573 | 278.93× |
| Mean reversion | 946 | 616.87 | 24.67 | 123.37 | **764.92** | 76.49% | 80.65% | 0.809 | 123,436 | 246.75× |
| Buy & hold | 1 | 7.89 | 0.32 | 1.58 | **9.78** | 0.98% | 80.64% | 9.779 | 998 | 3.15× |

The fee share is identical (80.645%) for every strategy because the frozen
model charges 25 bp per side against 6 bp per side of concession; the split is
arithmetic, not a strategy property. Fees dominate. Slippage is the next term;
spread is minor by construction.

### 3.1 The edge/friction ratio

This is the single most useful table in the audit. "Gross edge" is the
frictionless reference price move (`gross_pnl`) per unit of entry notional;
"friction" is total cost per unit of entry notional.

| Strategy | Round trips | Gross edge (bp/notional) | Friction (bp/notional) | Edge ÷ friction | Frictionless CAGR | Cost drag (% initial/yr) | Net CAGR |
|---|---:|---:|---:|---:|---:|---:|---:|
| Donchian | 548 | **+4.29** | 61.98 | **+6.9%** | +0.17% | 17.07% | −20.70% |
| MA trend | 1,565 | **−3.62** | 61.95 | **−5.8%** | −0.15% | 24.73% | −50.62% |
| Mean reversion | 946 | **+2.06** | 61.97 | **+3.3%** | +3.59% | 21.88% | −31.93% |

Friction is almost exactly 62 bp of notional in every run — a direct
consequence of 25 bp × 2 legs + 6 bp × 2 sides. The gross edge is 2–4 bp for
the two strategies that have any edge at all, and negative for MA trend.
Costs are therefore **15–30× the gross edge** for Donchian and mean reversion,
and MA trend is already loss-making before costs.

### 3.2 Two different "gross" numbers (important)

Stage 3AH reports `gross_return` = `(initial + Σ gross_pnl) / initial − 1`.
That is an **arithmetic add-back on the realised net path**, not a separate
frictionless simulation. Because costs shrink (or, for a winner, grow) the
equity path and therefore later position sizes, the add-back and the actual
frictionless re-run are not the same number:

| Strategy | 3AH gross add-back | Frictionless re-run | Why they differ |
|---|---:|---:|---|
| Donchian | +4.13% | **+0.59%** | net path shrank, so adding costs back to a smaller book overstates the frictionless edge |
| MA trend | −5.05% | **−0.53%** | same path effect; gross is negative either way |
| Mean reversion | +2.55% | **+13.13%** | positive edge compounds in the frictionless run; add-back on a shrunken path understates it |

The frictionless re-run is the correct counterfactual for "what would this
signal have earned with no costs". On that honest counterfactual, the gross
edge is **+0.17%/yr, −0.15%/yr and +3.59%/yr**. The 3AH report already
discloses the distinction; the audit confirms both numbers and recommends that
future stages quote the frictionless run, not the add-back, when discussing
signal quality.

---

## 4. Cost-model assessment

### 4.1 What the model charges

| Component | Frozen value | Applied to | Audit verdict |
|---|---:|---|---|
| Taker fee | 0.25% per side | entry and exit notional | **[V]** charged exactly; **[H]** conservative for a Nobitex USDT taker |
| Spread | 1 bp per side | adverse price concession | **[V]** charged; **not calibrated** to the venue |
| Slippage | 5 bp per side | adverse price concession | **[V]** charged; **not calibrated** to size/depth |
| Latency | 1 bar | fill at next open | **[V]** verified |
| Market impact | 0 | — | not modelled; small at ≈250 USDT but unmeasured |

### 4.2 Is 0.25% realistic for Nobitex?

**[V] Documented, dated facts from the project's own venue register**
(`docs/research/stage2zc/`, retrieved 2026-11-14): Nobitex's base-tier schedule
is **0.25% / 0.25% maker/taker on toman (IRT) markets** and
**0.10% / 0.13% maker/taker on tether (USDT) markets**. Market orders are
taker. Therefore:

- If the bot trades **BTCIRT**, 0.25% is the correct base-tier taker fee.
- If the bot trades **BTCUSDT**, 0.25% is **conservative**; the taker rate is
  0.13%.
- The dataset is **Binance BTCUSDT**, not a Nobitex book. The fee is therefore
  a plausible *proxy*, not a measured Nobitex execution cost.

**[V] The conclusion does not depend on the fee choice.** Re-running with the
USDT taker rate (0.13%/side, 6 bp concession) still loses: Donchian −38.23%,
MA trend −78.28%, mean reversion −54.02%. Removing the concession as well still
loses: −29.75%, −63.97%, −38.45%. The *low* 0.10% scenario in 3AH still loses:
−27.32%, −63.71%, −37.86%. Only the literally frictionless run gets Donchian
and mean reversion near or above zero (+0.59%, +13.13%), and MA trend stays
negative (−0.53%).

### 4.3 What is unknown, and why it matters

**[H]** For the actual venue and account, the following are **not measured**:
historical fee tier over 2021–2024, maker/taker mix, BTCIRT spread and depth,
tick/lot/min-notional, outage and latency behaviour, and size-dependent impact.
The 6 bp concession is almost certainly **optimistic for a BTCIRT book**, whose
spread and depth are thinner than Binance BTCUSDT. If true, the real friction is
*worse* than 62 bp, which strengthens (not weakens) the negative conclusion.
This is a measurement gap to close, not a reason to assume a better number.

### 4.4 Scenario summary (full interval, net return)

| Scenario | Fee/side | Donchian | MA trend | Mean reversion | Buy & hold |
|---|---:|---:|---:|---:|---:|
| Frictionless | 0.00% | +0.59% | −0.53% | +13.13% | +116.49% |
| Low | 0.10% | −27.32% | −63.71% | −37.86% | +115.95% |
| **Baseline** | **0.25%** | **−55.55%** | **−91.51%** | **−73.94%** | **+115.15%** |
| High | 0.40% | −76.64% | −98.95% | −93.93% | +114.04% |
| Nobitex USDT taker | 0.13% | −38.23% | −78.28% | −54.02% | +115.67% |
| Nobitex USDT taker, no concession | 0.13% | −29.75% | −63.97% | −38.45% | +115.93% |

The negative result is monotone in cost and there is no realistic fee tier in
the documented schedule that rescues it. **[V]**

---

## 5. Benchmark fairness

### 5.1 What is fair

The buy-and-hold benchmark is **fair on inputs**: same candles, same interval,
same 1,000 USDT, same entry/exit fee and 6 bp concession, same end-of-data
liquidation. It is not a free comparison. **[V]**

It is **not risk-matched**: buy-and-hold is 100% invested for essentially the
whole window, while the strategies deploy ≈25% of equity only 37–49% of the
time. Average capital deployed is ≈9–12%:

| Strategy | Time in market | Avg notional while in | Avg capital deployed | Net return | Net per unit of average deployed capital |
|---|---:|---:|---:|---:|---:|
| Donchian | 36.9% | 25.0% | 9.2% | −55.55% | −601% |
| MA trend | 48.8% | 25.0% | 12.2% | −91.51% | −750% |
| Mean reversion | 44.5% | 25.0% | 11.1% | −73.94% | −665% |
| Buy & hold | 100.0% | 100% | 100.0% | +115.15% | +115% |

### 5.2 Why the mismatch does not rescue the strategies

Three independent facts make the conclusion robust:

1. **Cash is the cleanest benchmark.** Over the same window, cash returned 0%
   with no risk and no orders. All three strategies destroyed capital. A
   strategy that loses money in a market that roughly tripled does not need a
   risk-matched benchmark to fail.
2. **They lose on risk-adjusted terms too.** Sharpe −2.78/−6.43/−3.38,
   Sortino −1.71/−4.66/−2.14, Calmar −0.37/−0.55/−0.43. Buy-and-hold has
   positive Sharpe/Sortino/Calmar, despite a −77.20% drawdown.
3. **They lose per unit of deployed capital.** Normalising by average exposure
   makes them look *worse*, not better: −601%, −750%, −665%.

**[H]** A perfectly risk-matched comparison would scale the strategies' position
sizes up by roughly 8–11× to match buy-and-hold's exposure. Because their
expectancy is negative per unit of notional, scaling does not create an edge; it
scales the loss. This is an inference from linear sizing, not a separate run.

**Benchmark verdict:** buy-and-hold is an honest *market* benchmark and a
dishonest *risk* benchmark. The report should say both. The strategies fail
against cash and against their own risk-adjusted metrics, so the benchmark's
larger drawdown does not weaken the negative conclusion. **[V]/[H]**

---

## 6. Behaviour analysis: why the edge is not there

### 6.1 Trade geometry versus the 2R target

1R is the realised risk (≈0.5% of equity); the 4% take-profit is ≈2R and the
2% stop is ≈1R. MFE/MAE are measured over the actual holding period, so they
are *censored* at exit — a trade that stops out early cannot show a later
recovery. Even with that caveat, the geometry is hostile:

| Strategy | Mean MFE | MFE p75 | MFE p90 | Mean MAE | Mean bars | Median bars | p90 bars | Longest loss streak |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Donchian | 1.163R | 2.036R | 2.307R | 0.939R | 20.6 | 15 | 48.3 | **28** |
| MA trend | 0.849R | 1.285R | 2.155R | 0.727R | 9.6 | 6 | 22.0 | **19** |
| Mean reversion | 1.163R | 1.968R | 2.339R | 1.177R | 14.4 | 5 | 34.0 | **15** |

**[V]** The average trade's best favourable excursion is ≈0.85–1.16R, well below
the 2R target. The target is reached only in the upper tail (75th–90th
percentile). Meanwhile the average adverse excursion is 0.73–1.18R — close to,
or beyond, the 1R stop. The bracket is therefore mis-sized for the move the
signals actually capture: the stop is nearly as reachable as the target, and the
strategy exits give back much of the favourable move.

### 6.2 Where the P&L actually comes from

Full interval, net P&L by exit reason (count / net P&L / win rate) **[V]**:

| Strategy | Take profit | Stop loss | Strategy exit ("portfolio target is flat") | End of data |
|---|---|---|---|---|
| Donchian | 152 / **+944.0** / 100% | 284 / **−1,327.3** / 0% | 111 / −173.8 / 14% | 1 / +1.5 / 100% |
| MA trend | 236 / **+877.8** / 100% | 478 / **−1,401.1** / 0% | 850 / −392.1 / 17% | 1 / +0.3 / 100% |
| Mean reversion | 221 / **+1,008.7** / 100% | 601 / **−2,039.5** / 0% | 124 / +291.4 / 100% | — |

The pattern is the same everywhere: the winners are the target exits, the
losses are the stop exits, and the stop bucket is larger in both count and
absolute P&L. The strategy-exit bucket is mixed: for Donchian and MA trend it is
a net drag (the signal exits after the move has failed), while for mean
reversion it is profitable (the reversion target is the signal itself). That is
the one economically coherent piece of behaviour in the set — and it is still
not enough to cover friction.

### 6.3 Not a tail event, not a few bad trades

| Strategy | Top trade share of gross wins | Top-3 share of gross wins | Longest losing streak |
|---|---:|---:|---:|
| Donchian | 0.90% | 2.71% | 28 |
| MA trend | 0.93% | 2.76% | 19 |
| Mean reversion | 0.66% | 1.97% | 15 |

**[V]** Profits are *not* concentrated in one or two trades. The largest winner
is under 1% of gross winning dollars and the top three are under 3%. Removing
the best trades would barely change the result; the loss is broad-based. This
rules out the common explanations "one bad outlier" or "we were one trade away".

### 6.4 Regimes

Full interval, gross / net by bucket **[V]** (net is negative in *every* bucket
for *every* strategy):

| Strategy | Bull | Bear | Sideways | Normal vol | High vol |
|---|---:|---:|---:|---:|---:|
| Donchian gross | +52.0 | −42.6 | +33.1 | +42.1 | +0.3 |
| Donchian net | −215.6 | −196.3 | −103.9 | −393.4 | −122.3 |
| MA trend gross | +11.3 | −93.0 | +38.2 | −3.8 | −39.7 |
| MA trend net | −315.4 | −344.6 | −117.8 | −459.2 | −318.7 |
| Mean reversion gross | **+140.3** | −7.1 | −66.2 | +43.9 | +23.1 |
| Mean reversion net | −50.7 | −363.3 | −156.7 | −343.2 | −227.6 |

**[H]** The gross patterns are intuitive: trend rules make money in trends and
lose in chop; mean reversion makes most of its gross in the bull leg. But no
bucket's gross edge is large enough to pay the friction of the trades it takes.
There is no "hidden regime" in this sample where the net result is positive.

### 6.5 Frequency, timeframe and direction

- **Frequency is the multiplier.** 548 / 1,565 / 946 round trips over 3.5 years
  is 157 / 448 / 271 per year. At ≈62 bp of notional and ≈25% notional, each
  round trip costs ≈15.5 bp of equity; the annual cost drag is ≈17–25% of
  initial capital. A 2–4 bp gross edge cannot survive that multiplication.
- **1h is the wrong battlefield for these rules.** The average hold is 9–21
  bars, so the rules pay a full round trip for a move of a few percent. Slower
  rules pay the same 62 bp for a much larger expected move.
- **Long-only spot is a structural handicap in a bear market, but not the main
  cause here.** The bear-regime gross for MA trend is −93.0; Donchian's bear
  gross is −42.6. Shorting is out of scope (spot only), so the correct response
  is fewer, better trades or no trades — not leverage or shorts.

### 6.6 Walk-forward consistency

**[V]** Across seven rolling six-month windows: Donchian negative in **7/7**,
MA trend **7/7**, mean reversion **6/7**. The one positive mean-reversion cell
is validation (+0.93% net), and its mean net R 95% CI includes zero. There is no
stable sub-period to salvage.

---

## 7. Ranked research opportunities

The ranking is by *expected information value per unit of risk*, under the
constraints: no tuning of the existing three, no ML/GA/search, no leverage, no
shorting. Each item states a falsifiable hypothesis, not a parameter to try.

### R1 — Make a cost-feasibility gate mandatory (methodology, not a strategy) **[R]**

**Hypothesis:** on 1h BTC under the frozen cost model, a rule needs a gross edge
of roughly ≥62 bp per round trip of notional just to break even, so any rule
whose gross edge is a few bp cannot work regardless of entry timing.
**Frequency:** n/a. **Cost sensitivity:** this *is* the cost question.  
**Data:** the existing 1h series plus this audit's edge/friction decomposition.  
**Failure mode:** setting the bar after seeing results, or treating a single
frictionless-positive run as an edge.  
**Falsification:** a pre-registered rule family that shows gross edge ≥ friction
on development *and* validation, then survives test. If none does, stop the
1h-intraday line of research.

### R2 — Lower-turnover / higher-timeframe trend (highest-value strategy bet) **[R]**

**Hypothesis:** BTC has persistent multi-day trends; a slower rule trades
≈10–40 times a year and holds days-to-weeks, so friction per unit of time falls
below the gross edge.  
**Frequency:** ≈10–40 round trips/yr (vs 157–448). **Cost sensitivity:** still
high, but each trade has a much larger expected move to pay for.  
**Data:** resample the existing 1h series to 4h/1d (or load native daily); keep
the same source and splits. Longer history would help power but is not
available in this dataset.  
**Failure mode:** too few trades → wide confidence intervals; the result is
regime-specific (e.g., only the 2021 trend); a single configuration is easy to
overfit.  
**Falsification:** mean net R 95% CI lower bound ≤ 0 on the untouched test
split, or failure of the high-cost scenario. One configuration only; no grid.

### R3 — Cost-reducing execution: maker/limit entries with a conservative fill model **[R]**

**Hypothesis:** resting limit entries convert taker 0.25% to maker 0.15%
(or 0.10% USDT) and earn the spread, materially lowering the 62 bp friction;
adverse selection and non-fills may offset part of it.  
**Frequency:** same signals as the underlying rule. **Cost sensitivity:** this
is the direct lever on the dominant term.  
**Data:** OHLC cannot resolve intrabar queue/fill. Needs L2/book data or an
explicit conservative fill model (fill only if price trades through the limit by
a stated margin; count and cost the missed trades).  
**Failure mode:** an optimistic fill assumption manufactures an edge; limit
orders systematically miss the best moves.  
**Falsification:** under the conservative fill model, net edge ≤ 0, or the fill
rate is too low to change the annual result.

### R4 — Venue-realism measurement for Nobitex (prerequisite, not alpha) **[R]**

**Hypothesis:** the Binance BTCUSDT proxy understates the spread, slippage and
outage cost of the venue the DEMO bots would actually trade; measuring them will
make the friction estimate worse, not better.  
**Frequency:** n/a. **Cost sensitivity:** directly sets the relevant friction.  
**Data:** Nobitex historical candles for BTCIRT/BTCUSDT, fee tier over time,
spread/depth snapshots, tick/lot/min-notional, outage log.  
**Failure mode:** no historical depth → spread still cannot be calibrated; the
proxy remains, and the report must say so.  
**Falsification:** a measured effective round-trip friction *below* the current
62 bp. That would weaken the cost argument but would still have to overcome a
2–4 bp gross edge.

### R5 — Volatility/regime-conditioned trade suppression (only after R1/R2) **[H]/[R]**

**Hypothesis:** filtering out entries whose expected move (e.g. an ATR-scaled
target) is below a multiple of round-trip cost removes negative-expectancy
trades without removing the winners.  
**Frequency:** reduces trade count by an estimated 30–70% (hypothesis, not
measured). **Cost sensitivity:** high — it is a cost filter.  
**Data:** existing 1h series.  
**Failure mode:** the filter threshold is a hidden parameter and will overfit;
regime labels are unstable at the boundary.  
**Falsification:** the improvement vanishes on test or under the high-cost
scenario, or the filtered mean net R CI still includes zero.

### Explicitly not recommended

| Direction | Why not |
|---|---|
| Increase size/leverage to "recover" | Negative expectancy per unit of notional; scaling multiplies losses. Also violates the no-leverage constraint. |
| Tune lookback/threshold/stop/target on 2021–2024 | Overfits the same sample and destroys the out-of-sample claim. 3AH explicitly warned against it. |
| Add more indicators to the 1h rules | More parameters, same 62 bp friction, no economic reason the edge becomes larger. |
| ML/GA/automated strategy search | Out of scope and, with this signal-to-cost ratio, a machine for finding overfit noise. |
| Shorting/futures | Out of scope; spot long-only. |
| "Diversify" across the three strategies | All three are long-only, highly correlated, and individually negative. Diversification does not create positive expectancy. |

---

## 8. Standardised strategy research protocol

This is the protocol the next stage should adopt. It is designed so a negative
result is publishable and a positive result is credible.

### 8.1 Pre-registration (before any code runs)

1. **One hypothesis, one rule, one configuration.** Write the economic
   mechanism, the signal, the entry/exit, the stop/target, the sizing, and the
   exact parameters. No parameter grid, no "try a few".
2. **State the falsification test and the acceptance criteria** (see 8.5)
   before seeing results.
3. **Declare the data and splits.** Fixed dataset fingerprint, fixed
   development/validation/test dates, no test peeking.
4. **Register the number of hypotheses** in the family, for multiple-testing
   accounting.

### 8.2 Data and execution invariants

5. **Immutable, fingerprinted data.** Record source id, row count, first/last
   bar, fingerprint and gap policy. Never edit the series in place.
6. **Warm-up strictly before the period.** No trade may open in the warm-up
   prefix; assert it.
7. **Next-bar-open fills, one-bar latency, 6 bp concession, fees on both legs,
   end-of-data liquidation.** Reuse the Stage 3AH engine unchanged.
8. **Report the effective risk and notional**, not just the configured
   `risk_fraction`. The 50% budget makes the effective risk ≈0.5%; state it.
9. **Long-only spot, one position, kill switches disabled** unless the
   hypothesis is specifically about a kill switch. If disabled, say so.

### 8.3 Cost accounting

10. **Baseline costs are fixed** at 0.25%/side, 1 bp spread, 5 bp slippage.
11. **Always report four scenarios**: frictionless, low, baseline, high, plus
    the venue-justified USDT taker scenario. Never choose the scenario after
    seeing the result.
12. **Quote the frictionless re-run, not the gross add-back**, when discussing
    signal quality. They differ because of path-dependent sizing.
13. **Express edge and friction in bp of notional** and report the ratio. A
    strategy whose gross edge is below friction cannot be rescued by timing.

### 8.4 Metrics and evidence

14. **Report the full set**: net/gross return, CAGR (with
    `insufficient_sample_for_annualisation` flag), annualised volatility,
    Sharpe, Sortino, max drawdown, Calmar, exposure, turnover, trade count,
    mean net R with a seeded bootstrap 95% CI, win rate with a Wilson 95% CI,
    profit factor, exit-reason P&L, regime attribution, per-period and
    walk-forward returns.
15. **Report concentration** (top trade / top-3 share) and the longest losing
    streak. A result that depends on one trade is not a result.
16. **Report the number of trials** and any selection history. Prefer a
    deflated Sharpe or an explicit family-wise caveat.
17. **Distinguish verified facts, hypotheses and recommendations** in the text.

### 8.5 Acceptance criteria (all must hold)

A candidate may be promoted out of research only if:

1. **Net return > 0** at baseline costs on the untouched test split **and** on
   the full interval.
2. **Mean net R 95% CI lower bound > 0** on the test split.
3. **Survives the high-cost scenario** with a positive net return or a mean net
   R CI above zero.
4. **Gross edge ≥ friction** at baseline on development *and* validation — the
   mechanism, not just the fit.
5. **Enough trades to matter**: ≥100 round trips on test, or an explicit
   low-power caveat and a longer evaluation.
6. **Stable across sub-periods**: positive in at least two of three splits, or a
   pre-registered structural reason why not.
7. **Beats cash**, and is either better than buy-and-hold risk-adjusted or
   explicitly justified as a diversifier with a stated role.

If any criterion fails, publish the negative result and retire the hypothesis.
The test split is used **once** per hypothesis family. A failed hypothesis
cannot be retried on the same test set; it needs a new hypothesis and a fresh,
untouched interval.

### 8.6 Reproduction and review

18. **One command reproduces the artifact.** The script records `git_commit`,
    dataset fingerprint and assumptions.
19. **Single process, one worker, resource-capped.** No parallel simulations,
    no Docker rebuilds for a research run.
20. **Independent audit** of any promotion candidate, as in this stage: re-run
    the ledger, re-derive the identities, recompute the metrics, check fills and
    labels. A result is not promoted on the summary JSON alone.

---

## 9. Recommendation for the next stage

**[R] Stage 3AJ — Cost-Feasibility Gate and One Lower-Turnover Pre-Registration.**

1. **Freeze the current three configurations and do not tune them.** Keep them
   in DEMO as observation objects, not as validated edges. Do not promote to
   LIVE.
2. **Run R1 as a gate, not a strategy search.** Write the minimum-edge
   criterion, then test **one** pre-registered higher-timeframe trend rule
   (R2) under the full protocol. If it fails, publish the negative result.
3. **In parallel, commission R3/R4 as measurement work**: a conservative
   maker-fill model and a Nobitex cost/depth data request. These do not promise
   alpha; they tell us whether the friction number is even right.
4. **Do not** increase size, add indicators, grid-search, or use ML/GA.
5. **Re-run this audit** on any candidate before promotion. The audit script and
   artifact are committed so the check is one command.

The strategic conclusion is uncomfortable but clear: **the bottleneck is not a
missing filter or a slightly wrong stop; it is that these 1h long-only rules
have almost no gross edge, and the venue's fee structure is large relative to
that edge.** The correct next move is fewer, larger-edge trades — or no trades —
not more optimisation of the current ones.

---

## 10. Direct answers to the audit questions

**1. Are the 3AH numbers correct and independently reproducible?**
**[V] Yes.** Every headline return, cost, trade count and metric reproduces
exactly from the re-run ledger; all accounting identities hold; fills, latency,
non-overlap and liquidation check out.

**2. Is there an accounting bug?**
**[V] No.** The only defect is a reporting label: configured risk is 1%, realised
risk is ≈0.5% because the 50% exposure budget binds. P&L is unchanged; the
backtest is conservative. Corrected in the 3AH table as "configured vs
effective", with no result altered.

**3. Where did the money go?**
**[V]** To fees first (80.65% of total cost), then slippage, then spread.
Donchian 596.86 USDT (59.69% of initial), MA trend 864.68 (86.47%), mean
reversion 764.92 (76.49%). Fees are 481.34 / 697.32 / 616.87.

**4. Is the cost model realistic for Nobitex?**
**[V]/[H]** The 0.25% taker is the documented IRT base tier and conservative for
USDT (0.13%). The 6 bp concession is **not calibrated** to the venue and is
likely optimistic for BTCIRT. Historic fees, spread, depth and outages are
unknown. The conclusion survives the low and USDT scenarios, so the uncertainty
does not rescue the strategies.

**5. Is the benchmark fair?**
**[V]/[H]** Fair on data, capital and costs; **not risk-matched** (buy-and-hold
is ~100% invested vs ~9–12% average deployed). The mismatch does not rescue the
strategies: they lose against cash, on Sharpe/Sortino/Calmar, and per unit of
deployed capital.

**6. What is the economic cause?**
**[V]** Gross edge of +2 to +4 bp/notional per round trip (negative for MA
trend) versus ≈62 bp/notional friction, repeated 157–448 times a year. Costs are
15–30× the edge; the 2R target sits above the average MFE; stops and give-back
exits dominate. It is a structural edge/friction mismatch, not a tail event or
a data bug.

**7. What are the best research directions?**
**[R]** R1 cost-feasibility gate; R2 lower-turnover/higher-timeframe trend;
R3 maker/limit execution with a conservative fill model; R4 Nobitex venue
measurement; R5 regime/cost suppression only after those. Explicitly reject
size increases, parameter tuning, indicator stacking, ML/GA and shorting.

**8. What protocol should be used?**
**[R]** The pre-registered protocol in §8: one hypothesis, fixed splits and
costs, full metric set, edge/friction ratio, acceptance criteria, single use of
the test split, publish negative results, independent audit before promotion.

**9. What next?**
**[R]** Stage 3AJ: run the gate and **one** lower-turnover pre-registration,
plus the two measurement tracks. Keep DEMO frozen; no LIVE.

---

## 11. Artifacts and reproduction

```bash
# from the repository root, with the pinned PostgreSQL source reachable
DATABASE_URL=postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot \
  .venv/bin/python backend/scripts/run_stage3ai_audit.py \
    --out docs/research/stage3ai/stage3ai_audit.json
```

The run is single-process and deterministic except for the seeded bootstrap
inside `summarize_run`. It loads 30,634 candles once and does not write any DEMO
state. The artifact records `git_commit`, dataset fingerprint, assumptions,
per-period engine and independent metrics, accounting and execution checks,
behaviour, cost decomposition and cost scenarios.

**Committed files**

| Path | Role |
|---|---|
| `backend/scripts/run_stage3ai_audit.py` | reproducible audit runner |
| `docs/research/stage3ai/stage3ai_audit.json` | compact machine-readable audit result |
| `docs/STAGE3AI_INDEPENDENT_AUDIT.md` | this report |

---

## 12. Limitations of this audit

- **Same engine, same assumptions.** The audit verifies the 3AH computation; it
  does not independently validate the engine against a second implementation.
  It does re-derive every identity and metric from the ledger.
- **Binance proxy, not the venue.** All conclusions about Nobitex costs are
  based on the project's dated venue register, not on measured fills.
- **OHLC path.** MFE/MAE and stop/target sequencing still depend on the engine's
  bar-resolution rules; the audit confirms the rules are applied consistently,
  not that they match reality.
- **One dataset, one asset, one timeframe.** No cross-asset or cross-venue
  confirmation.
- **Path-dependent gross add-back.** The audit explains why the 3AH gross
  add-back differs from the frictionless re-run; it does not claim the add-back
  is wrong, only that it is not a frictionless counterfactual.

---

## Appendix A — Audit invariant checklist

| Invariant | Result |
|---|---|
| 16/16 period × run recomputations match the engine summary | pass |
| `final = initial + Σ net` | pass, all runs |
| `Σ net = Σ gross − fees − spread − slippage` | pass, all runs |
| Fee = 0.25% of each leg's notional | 0 errors |
| Concession = 6 bp per side | 0 errors beyond one tick |
| Entry = next open × (1 + 6 bp) | 0 errors |
| Entry bar after signal bar | 0 errors / 6,123 checks |
| No overlapping positions | pass |
| No rejected signals / risk violations | pass |
| End-of-data liquidation counted | pass, 1 per affected run |
| 3AH headline numbers reproduced | pass, 0 mismatches |

## Appendix B — Effective sizing derivation

```
budget      = min(cash, 0.50 × equity)          # 50% portfolio exposure cap
risk_amount = budget × 0.01                     # configured 1% risk
            = 0.005 × equity                    # realised risk ≈ 0.5%
notional    = risk_amount / 0.02                # 2% stop distance
            = 0.25 × equity                     # ≈25% notional
```

Ledger confirmation (full interval, all three strategies): mean
`risk_fraction = 0.5002%`, mean `capital_fraction = 25.01%`, max
`risk_fraction = 0.5028%` (slightly above because equity had grown).
