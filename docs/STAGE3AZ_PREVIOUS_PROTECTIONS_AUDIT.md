# Stage 3AZ Previous Protections Audit

## Decision

**PRESERVED.** All five Stage 3AV exploits (A1, A2, B1, B2, B3) remain closed;
the original Stage 3AX strict-xfail regressions are now direct passing tests;
Stage 3AT/3AU protections (frozen config enforcement, sample-floor enforcement,
forbidden OHLCV parsing boundary) remain effective. The only strict xfails in
the Stage 3AZ run are eight newly added Stage 3AZ tests that directly document
the new residuals F1-F4; no previously required security regression is
concealed by a strict xfail.

## Audited locations and independent re-challenges

| Protection | Source location | Fresh Stage 3AZ challenge | Result |
| --- | --- | --- | --- |
| Stage 3AV A1 — forged configuration subclass | `stage3as/config.py:214-348`, module-level exact-type guards | Fresh subclass overriding `validate`, `canonical_dict`, `canonical_json`, `config_hash` passed to 17 APIs; all 24 frozen fields mutated individually | Rejected with `FrozenConfigurationError`; no override invoked; all field mutations rejected. |
| Stage 3AV A2 — altered embedded artifact config with copied hash | `config.py:150-211`, `integrity.py:733-928`, `harness.py:480-494` | 14 embedded mutations on both development and validation; top-level cost table alternate strings; config-hash malformed matrix; key-order/duplicate-JSON probes; combined tamper on either side | All rejected; both sides validated before combination; valid exact redirects accepted. |
| Stage 3AV B1 — semantic duplicate trades | `integrity.py:176-558` canonical decimal/UTC parsing and duplicate/conflict detection | Formatting-variant duplicates, conflicting same execution identity, duplicate IDs, missing/extra/float/bool/exponent/invalid fields | All semantic duplicates/conflicts rejected; genuinely distinct trades retained; exact decimal precision preserved. |
| Stage 3AV B2 — fabricated period metadata/sample counts | `integrity.py` period extraction/window validation; `harness.py` combined sample derivation | Swapped labels, shifted boundaries, wrong bars, forbidden/unauthorized flags, entry timestamps at boundaries, fabricated counts; sample-floor boundary matrix 39/40, 14/15/19/20, 7/8 quarters | Fabricated metadata rejected; counts derived only from canonical trades; below-floor cases INCONCLUSIVE; positive 40+20+8-quarter control reaches expected gates. |
| Stage 3AV B3 — contradictory events/trade rows | `integrity.py:559-730` canonical events and lifecycle reconciliation | Skipped contradictions, missing/duplicate entry or exit fills, reversed order, unknown reasons, wrong latency, duplicate signals, open position/pending signal at end, reused fill, non-final end-of-data liquidation | All rejected; valid lifecycle and final-bar end-of-data liquidation accepted. |
| Stage 3AT/3AU frozen configuration enforcement | `config.py:330-366`, all public entry points | Forged/mutated config through all APIs; every frozen field changed | Rejected before artifact consumption or override execution. |
| Stage 3AT/3AU sample-floor enforcement | `metrics.py` sample sizing; `harness.py` derive counts; `gates.py` G2 | `sample_size` override arguments rejected (`TypeError`); fabricated report counts rejected; 40/15 admissibility and 60/20/8 pass floors checked at boundaries | Enforced; no caller override exists. |
| Forbidden OHLCV parsing boundary | `stage3as/data.py:64-130`, `282-380`; `harness.py` evaluation entry | Forbidden periods rejected before file/hash access; synthetic overlap rejected; incremental scanner never decodes forbidden/malformed payload bytes | Enforced; see `STAGE3AZ_FORBIDDEN_DATA_BOUNDARY_AUDIT.md`. |
| Stage 3AX original residual regressions | `test_stage3ax_independent_audit.py` vs Stage 3AY tests | Null config hash, tampered summaries, negative quantity, zero-cost false PASS | All now rejected by direct passing tests (no strict xfail remaining in Stage 3AX/3AY for these). |

## Regression evidence and strict-xfail accounting

The targeted Stage 3AZ/3AY/3AX/3AS/3AT/3AU/3AV/3AW/3AQ/3AR/3AL/3AM run
(other than the four newly added Stage 3AZ tests) passed all 565 prior tests
and all Stage 3AZ non-xfail tests. The eight strict xfails are:

1. six `test_r2_nan_in_source_report_fields_must_be_rejected[...]` cases (F1);
2. `test_r2_regime_context_metrics_must_be_rejected_when_forged` (F3);
3. `test_stage3az_f2_gate_decision_must_not_depend_on_unbound_curve_marks` (F2).

No test was deleted, skipped, weakened, or converted from an existing failure
to xfail during Stage 3AZ. Direct passing tests separately demonstrate the
current behavior and residual risk (`test_r2_regime_context_forgery_is_accepted_and_published`,
`test_stage3az_f2_curve_mark_rewrite_flips_g7_and_combined_decision`, etc.).

## Frozen hashes verified unchanged

- Preregistration: `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Evaluation configuration hash: `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Stage 3AQ candidate: `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
