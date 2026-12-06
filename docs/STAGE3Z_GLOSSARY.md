# Stage 3Z — Glossary

| Term | Definition |
| --- | --- |
| **REGISTERED** | An experiment state indicating the definition is persisted but not executed. |
| **Backtest** | A simulation of the strategy on historical data. |
| **Fingerprint** | A SHA-256 hash of the exact configuration, dataset, or hypothesis. |
| **Gap** | A missing hourly candle in the development interval. |
| **Reserved data** | Market data in [2024-07-01, 2026-09-01) — strictly excluded. |
| **Warm-up** | Bars consumed before the strategy can generate signals (20 bars for Donchian). |
| **Preflight** | A data quality gate that checks all conditions before registration. |
| **Idempotent** | Repeated identical requests return the same result without side effects. |
| **Canonical decimal** | A string representation of a decimal number (e.g., "0.02"). |
| **Authorization gate** | A deny-by-default control that requires explicit approval. |
| **Owner decision** | An explicit approve/reject/needs-revision response from the owner. |
| **Content fingerprint (3h.1)** | The canonical fingerprint of the accepted ingestion population. |
| **Ingestion** | The process of importing market data into the database. |
| **Reconciliation** | Verification that stored data matches the source file exactly. |

Status: GLOSSARY COMPLETE.
