# Stage 3M research path comparison

**Status: decision preparation only. No market has been selected. No experiment, backtest, validation, walk-forward, OOS, Gate 2/Gate 5 action, paper/live trading, order submission, data ingestion, or restricted/reserved data access was performed. This recommendation is advisory; the owner selects the path.**

Baseline for this document: branch `main`, clean worktree,
`HEAD == origin/main == 95ffc7a8387484a548f4bdb5dfd00670c1956898`.

## Evidence labels

- **[V] Verified** — observed directly in repository code, tracked metadata, or a focused read-only test during Stage 3M.
- **[D] Documentation claim** — recorded in prior audit/owner records but not re-executed in Stage 3M.
- **[U] Unverified / owner action** — not checkable from this environment without explicit owner action or authorization.

## 1. Baseline inventory

| Item | Finding | Evidence |
| --- | --- | --- |
| Stage 3K proposal | BTC/IRT `1h` Donchian breakout, 2021-01-01 to 2024-01-01, proposed only and not authorized | [V] `docs/STAGE3K_FIRST_EXPERIMENT_PROPOSAL.md` |
| Stage 3K decision | READY WITH CONDITIONS; not execution authorization | [V] `docs/STAGE3K_RESEARCH_READINESS_AUDIT.md`, `docs/STAGE3K_FINAL_ACCEPTANCE.md` |
| Stage 3L decision | Remediation PASS; BTC/IRT proposal remains blocked and not authorized | [V] `docs/STAGE3L_FINAL_ACCEPTANCE.md` |
| Authorized development interval | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` for the Gate 1 research leg only | [D] `docs/STAGE3I_TEMPORAL_VALIDATION_AUDIT.md`, Stage 2ZC records |
| Reserved interval | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`; not decoded in Stage 3M | [D] same records; [V] no reserved data was read here |
| Runtime PostgreSQL | Application/migration default is PostgreSQL; local `127.0.0.1:5432` was unavailable in Stage 3L | [V] `backend/app/core/config.py`, `backend/alembic/env.py`, Stage 3L acceptance |
| Alembic code head | `20261201_0011 (head)` | [V] `cd backend && ../.venv/bin/python -m alembic heads`, exit `0` |
| Runtime DB revision | Not verified; no DB was started, migrated, seeded, reset, or queried | [V] Stage 3L acceptance; Stage 3M did not retry a connection |
| Strategy registry | `donchian_breakout` is registered; defaults match the proposal | [V] `backend/app/services/backtest/baselines.py`, `backend/app/services/backtest/registry.py` |
| Timeframes | `5m`, `15m`, `1h`, `4h`, `1d` are declared; `1h` is supported | [V] `backend/app/schemas/market_data.py` |
| Provider defaults | Config default is Kraken; Docker Compose backend default uses `MARKET_DATA_PROVIDER=kraken` and DB host `postgres` | [V] `backend/app/core/config.py`, `docker-compose.yml` |
| Kraken symbol mapping | Quote whitelist is USDT/USD/EUR/GBP/CAD/JPY/AUD/CHF; IRT is absent | [V] `backend/app/services/market_data/kraken.py` |
| Binance adapter | Generic symbol string forwarding; no project-configured BTCIRT path, dataset, or provenance found | [V] `backend/app/services/market_data/binance.py`, provider/config files, dataset inventory |
| Provider unit checks | Kraken and Binance mock transport tests passed (5 tests) without network access | [V] focused pytest command in section 8 |
| Hypothesis binding | Optional immutable binding exists; it grants no authorization | [V] Stage 3L implementation and acceptance |

## 2. BTCUSDT dataset reference verification

The historical reference `data/datasets/BTCUSDT-5m-20210101-20260901.json` resolves in this checkout to `backend/data/datasets/BTCUSDT-5m-20210101-20260901.json`.

| Check | Result | Classification |
| --- | --- | --- |
| File existence | Present, 256,461,100 bytes, mtime 2026-10-03 | [V] `stat`, `ls -l` |
| Git tracking | Candle JSON files are ignored by `.gitignore`; only `manifest.json` is tracked | [V] `git ls-files`, `git check-ignore -v` |
| Manifest entry (`5m`) | BTCUSDT, 2021-01-01T00:00:00+00:00 to 2026-08-31T23:59:59.999+00:00, 595,659 / 595,872 bars, 7 gaps, 213 missing bars, recorded SHA-256 | [V] tracked `backend/data/datasets/manifest.json` |
| Manifest entry (`1h`) | BTCUSDT, same full span, 49,642 / 49,656 bars, 7 gaps, 14 missing bars, recorded SHA-256 | [V] same manifest |
| Direct `1h` artifact | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` exists, 21,653,180 bytes | [V] `stat` |
| Full-window authorization | The file spans beyond 2024-07-01 into the reserved interval; the full file is **not** entirely within the authorized development range | [V]+[D] manifest plus governance records |
| Proposed 2021–2024 subwindow | Inside the authorized development interval as a proposed window; not verified by decoding candles in Stage 3M | [D]+[U] proposal and governance records |
| Duplicate / ordering checks | Not re-run. Manifest reports gap counts; prior Stage 2Z documentation reports ordering/duplicate checks and dev-block hashes | [D] `docs/research/stage2zc/STAGE2ZC_DATA_PROVENANCE_AND_QUALITY_REPORT.md` |
| Full-file SHA recomputation | Not performed: the approved integrity script scans the full file, including the reserved tail | [V] read-only decision in Stage 3M |
| Source provenance | Manifest has no source/provider/extraction-date field; prior audit records extraction date missing and source as Binance, not Nobitex | [D] Stage 2ZC provenance report |
| 5m to 1h derivation | No general OHLCV resampler was identified; a direct 1h artifact already exists. Prior audit describes timeframes as supplied series, not mechanically derived | [V]+[D] code search plus Stage 2ZC report |

**Conclusion:** the BTCUSDT reference exists and has tracked manifest metadata, but it is a local ignored artifact whose full span overlaps reserved data. Any future use requires an explicitly bounded development-window read path and provenance verification; Stage 3M did not rely on the full file.

## 3. Path A — BTCUSDT using existing development data

### Investigation

| Question | Finding |
| --- | --- |
| Existing provider support | BTCUSDT is compatible with both inspected adapters and is the configured/default symbol path. Kraken maps BTCUSDT to `BTC/USDT`; Binance forwards `BTCUSDT` directly. [V] |
| Authorized development data | The known dataset is Binance BTCUSDT research data; the proposed 2021–2024 window lies inside the authorized development block, but the file contains a reserved tail. [V]+[D] |
| Historical coverage | Full manifest span is 2021-01-01 to 2026-08-31; the authorized development portion ends 2024-07-01. No dev-only gap breakdown is in the manifest. [V] |
| Timeframe support | `1h` is supported, and a direct 1h artifact exists. No need to derive 1h from 5m for the smallest viable version. [V] |
| Strategy compatibility | `donchian_breakout` exists, is registered, long-only, and has matching defaults. It is a scientific control, not a validated edge. [V] |
| Accounting compatibility | Defaults are USDT accounting and USDT quote; the engine accounts in the quote currency implied by the symbol. [V] |
| Cost-model requirements | Existing fractional fee/spread/slippage/latency model applies; defaults are labelled assumptions, not measured venue facts. Owner must approve values. [V] |
| Provenance readiness | Manifest SHA-256 and prior dev-block hashes exist, but runtime DB/provenance verification remains unavailable. [V]+[D]+[U] |
| Required implementation | Bounded dev-window data selection, deterministic decimal parameter transport, explicit warm-up handling, and owner-approved definition. No new provider is required. [V]+[U] |
| Main risks | Reserved tail in the same file; gap counts; USDT rather than IRT economics; cost assumptions; no validation/OOS; runtime DB unavailable. [V] |

### Smallest viable version

- Symbol/timeframe: `BTCUSDT`, `1h`, from the existing direct 1h artifact or an approved bounded development extract.
- Period: an owner-selected window entirely inside `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`; no reserved-range access.
- Strategy: fixed `donchian_breakout` with the exact parameter set frozen after the deterministic decimal-transport design is approved.
- Costs: explicit frozen fractional assumptions, clearly labelled as research assumptions.
- Controls: existing flat/random/buy-and-hold capability; no optimization or search.
- Provenance: dataset identity, manifest verification, strategy source identity, run manifest, and reconciliation after authorization only.

### Critical blockers

1. Owner has not selected BTCUSDT and has not approved substitution for BTC/IRT.
2. Decimal strategy parameters have no typed JSON transport yet.
3. Runtime DB and stored-provenance verification are unavailable.
4. Full dataset file overlaps reserved data; bounded dev-only handling must be defined.
5. Warm-up exclusion and sample-size interpretation remain owner decisions.

### Research question it could legitimately answer

Under the existing project cost model and a fixed parameter set, what is the development-range behaviour of a long-only Donchian breakout on Binance-style BTCUSDT 1h data relative to flat/random controls? It cannot answer a BTC/IRT or Nobitex-execution question.

### Limitations after implementation

Single instrument, single development window, supplied data with known gaps, unresolved extraction-date provenance, assumed costs, no OOS/validation claim, and no deployment implication.

## 4. Path B — BTC/IRT with a suitable data source

### Investigation

| Question | Finding |
| --- | --- |
| Existing provider support | No verified BTCIRT path. Kraken rejects IRT quote assets; Binance is generic but no BTCIRT pair, configured source, or provenance exists in the repository. [V] |
| Authorized development dataset | No BTCIRT development dataset was found in the dataset inventory or manifest. [V] |
| Historical data provenance | Existing ingestion records raw provider pages, request metadata, catalog source/instrument, validation report, and Parquet output. Any new source must follow an equivalent provenance pattern. No external source was contacted. [V] |
| Provider/ingestion changes | A new or extended provider would need symbol convention, UTC-aligned OHLCV normalization, metadata capture, raw payload preservation, and tests. Not built in Stage 3M. [V]+[U] |
| Accounting compatibility | `accounting_currency` is a free-form letters-only label; no FX conversion or IRT-specific settlement model was found. The engine assumes quote-currency accounting and fractional base sizing. [V] |
| Cost representation | Current costs are fractions of notional with six-decimal price quantization; no IRT tick/lot/minimum-notional or venue-specific fee schedule is enforced. Published IRT base fees exist in documentation only. [V]+[D] |
| Market-data assumptions | OHLCV-only, single-instrument, next-open fill with latency; no order book, quotes, fills, rejects, or venue outages. [V] |
| Required implementation | Approved source/provider, ingestion/provenance, decimal transport, owner-reviewed IRT cost/currency/tick/lot assumptions, and bounded dev-window data. [U] |
| Main risks | No verified source; venue/provenance gap; currency and cost ambiguity; higher implementation surface; runtime DB unavailable. [V]+[U] |

### Documented-but-not-implemented BTC/IRT facts

Prior Stage 2ZC documentation records that Nobitex examples include a `BTCIRT` market, that IRT is the quote currency for those examples, and that the published base-tier fee for toman markets is `0.25% / 0.25%` maker/taker, retrieved 2026-11-14. It also records that dynamic minimum notional, current tick/lot values, historical fees, spread, depth, slippage, fills, and latency remain unknown. These are documentation claims, not implementation evidence, not measured costs, and not a reason to connect to a venue. [D]

### Smallest viable version

- Obtain an explicit owner-approved BTCIRT development data source and provenance standard.
- Add a narrow provider/ingestion path that produces UTC-aligned `1h` OHLCV with raw metadata and the existing validation/reporting flow.
- Apply the same deterministic decimal parameter transport design.
- Freeze an IRT accounting currency, initial capital unit, and owner-reviewed cost/tick/lot assumptions before any run.
- Keep the period inside the authorized development range and exclude the reserved interval.

### Critical blockers

1. No existing provider supports BTC/IRT in the inspected code.
2. No authorized BTCIRT dataset or provenance was found.
3. No IRT cost, tick/lot, minimum-notional, or currency-conversion model is implemented.
4. Decimal parameter transport is unresolved.
5. No external data source may be contacted or ingested in this stage.

### Research question it could legitimately answer

After an approved source and cost model exist: what is the development-range behaviour of the fixed Donchian rule on the owner-approved BTC/IRT market data under explicitly frozen IRT-denominated assumptions? It still could not answer validation/OOS, Gate 2/Gate 5, profitability, or deployability questions.

### Limitations after implementation

New-source provenance risk, venue-specific microstructure uncertainty, assumed IRT costs, single-window result, no OOS/validation, and no evidence of executable Nobitex economics.

## 5. Side-by-side comparison

Qualitative effort only; no person-days or schedule are asserted. Assumptions: the same fixed strategy, no parameter search, no OOS, and an owner-selected development window.

| Dimension | Path A: BTCUSDT | Path B: BTC/IRT |
| --- | --- | --- |
| Existing provider support | Verified for BTCUSDT in Kraken/Binance adapters and defaults | Not supported; Kraken excludes IRT and no configured BTCIRT path exists |
| Authorized development data | Existing Binance BTCUSDT files with tracked manifest; bounded development window still must be selected | No dataset found; must be commissioned/approved |
| Historical coverage | Full file 2021-01-01 to 2026-08-31; overlaps reserved tail after 2024-07-01 | Unknown; depends on new source |
| Timeframe support | `1h` supported; direct 1h artifact exists | `1h` schema-supported, but no BTCIRT 1h data exists |
| Strategy compatibility | Same `donchian_breakout` code; decimal transport still required | Same strategy code; decimal transport still required |
| Accounting compatibility | USDT quote/default model fits current conventions | Currency label accepted, but no FX/IRT settlement or conversion model |
| Cost-model requirements | Use frozen fractional assumptions; owner review still required | Venue/currency-specific fee, tick/lot, spread, slippage, and minimum-notional review required |
| Provenance readiness | Manifest SHA and prior dev-block hashes; runtime DB verification unavailable | None in repository; new provenance path required |
| Required implementation | Bounded data selection + decimal transport + explicit warm-up definition | New provider/ingestion + provenance + decimal transport + IRT cost/accounting review |
| Main risks | Reserved tail, gaps, USDT≠IRT economics, assumed costs, no OOS | No source, no provenance, venue/cost ambiguity, higher build surface |
| Estimated engineering effort | Low-to-moderate, assuming owner selects BTCUSDT and runtime DB is made available | High, assuming an approved source and owner-reviewed venue assumptions |
| Remaining owner decisions | Market substitution, period, costs, warm-up, DB availability, authorization | Source, market status, costs/currency, provider scope, period, warm-up, DB availability, authorization |

## 6. Advisory recommendation

If the owner's priority is the smallest controlled falsification attempt using infrastructure already present, **Path A is the lower-risk candidate** because BTCUSDT provider support, a direct 1h artifact, manifest metadata, and USDT accounting conventions already exist. It still requires explicit owner selection; it is not an approved substitute for BTC/IRT.

If the owner's priority is specifically the original BTC/IRT question, **Path B is the only path that can answer it**, but it requires a new approved data source and substantially more provenance, cost, and accounting work before a run could be considered.

Counterargument to Path A: it changes the market and currency from the Stage 3K proposal, so any apparent result would not transfer to BTC/IRT economics. Counterargument to Path B: it adds implementation and provenance risk before the first controlled experiment, and published venue documentation is not execution evidence.

**No path is selected by this document. The owner must decide.**
