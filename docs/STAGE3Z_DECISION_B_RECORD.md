# Stage 3Z — Decision B: Immutable Hypothesis Record Creation

## What creating the record does

1. Persists the approved hypothesis text and version (v1).
2. Establishes an immutable identity/fingerprint that later experiments bind to.
3. Provides traceability for later hypothesis revisions (v2, v3, …).

## What it does NOT do

- It does **not** authorize registration or execution.
- It does **not** create an experiment record.
- It does **not** execute a backtest.
- It does **not** run validation or OOS.

## Record properties

| Property | Value |
| --- | --- |
| Version | `1` |
| ID format | `hy_<fingerprint[:32]>` |
| Definition fingerprint | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Immutability | Version 1 is never overwritten; revisions append new versions. |
| Revisions | Require `version == current_version + 1` and `previous_fingerprint == latest_fingerprint`. |

## Owner response options

- **APPROVE**: The owner authorizes creating exactly one immutable hypothesis record.
- **REJECT**: The owner refuses to create a hypothesis record.
- **NEEDS REVISION**: The owner specifies changes to the payload or conditions.

## Conditions

If APPROVED, decision A (hypothesis approval) must also have been approved.
Decision D (registration) requires B to have been approved.

Status: OWNER DECISION REQUIRED.
