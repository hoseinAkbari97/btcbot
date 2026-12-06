# Stage 3Z — Dataset Identity Verification

## Source

| Item | Value |
| --- | --- |
| Source ID | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| Source `provider_type` | `dataset_file` |
| Source enabled | true |
| Dataset file SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |

## Import batch

| Item | Value |
| --- | --- |
| First ingestion ID | `4dc31910-9e3a-44df-b396-ba2f4348c13e` |
| Idempotent re-run ID | `77955dfa-c43c-4641-aeed-0e70cffe8178` |
| Importer version | `3v.1` |
| Report `import_kind` | `dataset_file` |
| Report `reconciliation_status` | `passed_with_gaps` |
| Report `passed` | `false` |
| Content fingerprint (`3h.1`) | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Stored rows (development) | 30,634 |
| Reserved rows stored | 0 |

## Verification

- Source is enabled and present in PostgreSQL.
- Ingestion report is `passed_with_gaps` with `passed=false`.
- Content fingerprint matches the source file.
- Import is idempotent (re-run ID is different, fingerprint identical).
- No reserved rows stored (0).

Status: VERIFIED (read-only queries; no records modified).
