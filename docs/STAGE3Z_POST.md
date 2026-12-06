# Stage 3Z — Post-Decision Document

## After owner decisions

Once the owner completes all five decisions in `docs/STAGE3Z_OWNER_DECISION_FORM.md`:

### If A–D are approved:

1. Agent creates the immutable hypothesis record (v1).
2. Agent registers the experiment in `REGISTERED` state.
3. Agent provides the experiment ID and immutable fingerprints.
4. If E is also approved: agent authorizes backtest execution (future stage).

### If any decision is REJECTED or NEEDS REVISION:

1. Agent records the decision and specifies changes.
2. Agent updates the decision form and recomputes the fingerprint.
3. Owner may resubmit revised decisions.

### If E is approved but A–D are not:

1. Agent records that execution authorization is pending governance.
2. No backtest runs until A–D are also approved.

## Fingerprint recomputation

The package fingerprint is recomputed from the exact contents of the completed
decision form. This ensures that later changes cannot inherit old approvals.

## Status after owner response

- **All approved**: READY FOR NEXT STAGE (hypothesis + experiment registered, possibly execution).
- **Some rejected**: Agent records rejections, owner may revise and resubmit.
- **Pending**: Agent waits for owner completion.

Status: WAITING FOR OWNER DECISIONS.
