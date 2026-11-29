import assert from "node:assert/strict";
import test from "node:test";

import {
  aggregationRows,
  foldRole,
  foldWarnings,
  formatFraction,
  formatUtc,
  stateLabel,
} from "../.test-dist/lib/validation-view.js";

function fold(overrides = {}) {
  return {
    id: "fold-1",
    fold_index: 0,
    partition: {
      partitions: [
        { role: "development", start: "2024-01-01T00:00:00Z", end: "2024-01-01T00:20:00Z", context_start: null },
      ],
    },
    excluded: [],
    warnings: ["warm-up context is recorded but never evaluated"],
    dataset_fingerprint: "unavailable",
    configuration_fingerprint: "config",
    strategy_name: "buy_and_hold",
    strategy_version: "1",
    run_id: null,
    report_id: null,
    verification_status: "unavailable",
    execution_status: "not_authorized",
    failure_reason: "no recorded authorization matches this reference",
    execution_permitted: false,
    ...overrides,
  };
}

const aggregation = {
  total_folds: 3,
  executed_folds: 1,
  failed_folds: 0,
  unavailable_folds: 2,
  unverified_folds: 2,
  per_fold: [],
  net_return_min: 0.01,
  net_return_median: 0.02,
  net_return_max: 0.05,
  net_return_dispersion: 0.04,
  worst_fold_index: 0,
  median_fold_index: 1,
  pooled_trade_stats: null,
  pooling_blockers: ["at least one fold did not complete"],
  limitations: ["no single robustness score is computed"],
};

test("state labels distinguish authorization from execution", () => {
  assert.equal(stateLabel("plan_created"), "Plan created");
  assert.equal(stateLabel("oos_authorized"), "OOS authorized (not executed)");
  assert.equal(stateLabel("oos_result_verified"), "OOS verified");
  assert.equal(stateLabel("not_authorized"), "Not authorized");
  assert.equal(stateLabel("unknown_value"), "unknown_value");
});

test("aggregation rows expose dispersion without a robustness score", () => {
  const rows = aggregationRows(aggregation);
  const byLabel = Object.fromEntries(rows.map((row) => [row.label, row.value]));
  assert.equal(byLabel["Total folds"], "3");
  assert.equal(byLabel["Unavailable"], "2");
  assert.equal(byLabel["Worst fold"], "1.00%");
  assert.equal(byLabel["Median fold"], "2.00%");
  assert.equal(byLabel["Dispersion"], "4.00%");
  assert.equal(byLabel["Pooled trades"], "Blocked");
  assert.equal(rows.some((row) => /robustness score/i.test(row.label)), false);
});

test("fold role uses the most restrictive partition", () => {
  assert.equal(foldRole(fold()), "development");
  assert.equal(
    foldRole(
      fold({
        partition: {
          partitions: [
            { role: "development", start: "a", end: "b", context_start: null },
            { role: "oos", start: "b", end: "c", context_start: null },
          ],
        },
      }),
    ),
    "oos",
  );
});

test("fold warnings disclose missing authorization and verification", () => {
  const warnings = foldWarnings(fold());
  assert.equal(warnings.length, 4);
  assert.ok(warnings.some((item) => item.includes("No matching active authorization")));
  assert.ok(warnings.some((item) => item.includes("No integrity verification")));
  assert.equal(foldWarnings(fold({ warnings: [], failure_reason: null, execution_status: "completed", verification_status: "verified" })).length, 0);
});

test("formatting preserves missing values", () => {
  assert.equal(formatUtc(null), "—");
  assert.equal(formatUtc("2024-01-01T00:00:00Z"), "2024-01-01T00:00:00Z");
  assert.equal(formatFraction(null), "—");
  assert.equal(formatFraction(0.0512), "5.12%");
});
