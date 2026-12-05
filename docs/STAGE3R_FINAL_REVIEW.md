# Stage 3R — Final Review

**STATUS: READ-ONLY GOVERNANCE REVIEW — NO EXECUTION — NO AUTHORIZATION**

This review verifies the Stage 3P and Stage 3Q claims against the current code and
records whether the Stage 3R owner decision package is ready. No hypothesis or
experiment record was created. No market data was read, scanned, decoded or
queried. No persistent service was started, stopped, reset or migrated. No
strategy parameter, cost assumption, threshold or authorization gate was changed.

---

## 1. Repository State

| Item | Value |
| --- | --- |
| Branch | `main` |
| Review base HEAD | `852692238a218ee1e758eeef662ef05e3e88e817` |
| `origin/main` at review base | identical to HEAD |
| Worktree at review base | clean |
| Stage 3R docs | committed after the review base in small increments |
| Alembic code head | `20261201_0011` (single head) |
| Runtime PostgreSQL revision | not verified — no btcbot PostgreSQL instance is running |
| Stage 3Q final acceptance | `READY WITH CONDITIONS` |
| Stage 3R scope | documentation, code inspection, synthetic-fixture tests |

---

## 2. Method

Stage 3R read the Stage 3P authorization package and review, the Stage 3Q
operational readiness and acceptance documents, and the Stage 3K/3N/3O proposal
and readiness documents. It then inspected the current implementation rather
than relying on those documents:

- hypothesis model, schemas, identity, lifecycle, repository, service, and API;
- experiment schema, model, orchestration service, repository, and API;
- decimal canonicalization, strategy registry, adapter, and baseline strategy;
- dataset manifest, candle loader, dataset identity, and strategy identity;
- Docker Compose, application settings, Alembic environment and revision chain;
- the existing synthetic-fixture test coverage.

Two test groups were re-run with `-o addopts=""` so the pass counts were visible.
No test used market data, a persistent database, or a running service.

---

## 3. Stage 3P Claim Verification

| # | Stage 3P claim | Current verification | Verdict |
| --- | --- | --- | --- |
| 1 | No hypothesis record exists and no binding has been applied | No record was created in Stage 3R; the hypothesis API and append-only service exist and were inspected. Runtime database rows could not be inspected because PostgreSQL is not running. | **Confirmed for this work; runtime absence not re-queried** |
| 2 | The current codebase has no registration-only operation | `EXPERIMENT_STATES` has no `REGISTERED`; `ExperimentOrchestrationService` has no `register()`; `POST /api/v1/experiments` calls `submit()`, which loads candles, calls `run_backtest()`, and evaluates. A rejected submission still persists a rejected record. | **Confirmed** |
| 3 | Decimal transport is unresolved and blocks the proposal | Stage 3O implemented `canonical_decimal_string()`, registry `decimal_parameters`, and adapter conversion to `Decimal` before strategy construction. `donchian_breakout` declares `stop_fraction`, `target_multiple`, and `risk_fraction`. The Stage 3P blocker is stale. | **Resolved by later code; Stage 3P statement is stale** |
| 4 | Current strategy source SHA-256 is `6374b66e…` | `sha256sum backend/app/services/backtest/baselines.py` returns `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2`. However, `strategy_identity("donchian_breakout").source_sha256`, which is what a run manifest records, returns `caff67ce7bcf89a1f8e39fa31af4e1f322e8a91be44ec76feb0f6d242539745d`. | **Partially correct: file hash vs runtime function-source hash** |
| 5 | Pre-Stage 3O hash `263be88a…` is stale | Stage 3O commit `4cb5ae7` edited `baselines.py` to declare decimal parameters; the old hash is historical. | **Confirmed stale** |
| 6 | PostgreSQL is unavailable and runtime revision is unverified | No btcbot PostgreSQL container is running; no connection or migration was attempted. Compose and settings are internally consistent, and the Alembic code head is `20261201_0011`. | **Confirmed** |
| 7 | The dataset file is `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` with manifest SHA-256 `52e9ce9b…` | `backend/data/datasets/manifest.json` contains the 1h entry with 49,642 bars, 7 gaps, 14 missing bars, and SHA-256 `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`. Candle files are git-ignored; only the manifest is tracked. | **Confirmed for the file; not evidence of database rows** |
| 8 | Hypothesis binding ignores lifecycle status and resolves the exact version before candle access | `resolve_hypothesis_binding()` calls `require_version()` and deliberately ignores status; `submit()` resolves it before `load_candle_selection()`. | **Confirmed** |
| 9 | Warm-up is not automatically excluded in the simple development path | No warm-up exclusion appears in the backtest, experiment, or evaluation path inspected. The strategy itself returns `HOLD` until `lookback + 1` bars. | **Confirmed** |
| 10 | No validation/OOS execution path is authorized | `EvaluationConfig.allowed_modes` remains `("research",)`; the authorization gate remains deny-by-default. | **Confirmed** |

The most consequential Stage 3P corrections are item 3 (the decimal blocker was
fixed after Stage 3P) and item 4 (the file hash and the runtime source hash are
different identifiers for the same reviewed source).

<!-- APPEND -->
