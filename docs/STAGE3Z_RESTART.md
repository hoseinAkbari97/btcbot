# Stage 3Z — Restart Document

## Restart conditions

Stage 3Z may need to be restarted if:

1. The owner provides new or modified decisions.
2. The decision form content changes significantly.
3. A new technical blocker is discovered.
4. PostgreSQL state changes (e.g., new data added).

## Restart process

1. Agent records current state.
2. Owner provides new/modified decisions.
3. Agent recomputes the package fingerprint.
4. Agent proceeds with updated decisions.

## Notes

- The package fingerprint (`7a0c0ad7ffd33146cf72342b3fe53c9f`) ensures that
  later changes cannot inherit old approvals.
- If the decision form content changes, the fingerprint must be recomputed.
- All previous commits are preserved; a restart adds new commits on top.

Status: READY FOR RESTART.
