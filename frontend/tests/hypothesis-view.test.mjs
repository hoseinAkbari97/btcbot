import assert from "node:assert/strict";
import test from "node:test";

import {
  criterionOutcomeRows,
  criterionRows,
  multipleTestingRows,
} from "../.test-dist/lib/hypothesis-view.js";

test("criterion rows preserve proposed and approved status", () => {
  const rows = criterionRows([
    {
      name: "mme_r",
      metric_path: "trades.expectancy",
      direction: "min",
      threshold: "0.10",
      unit: "R",
      status: "approved",
      approval_reference: "owner-ref",
      rationale: "synthetic",
      source: "fixture",
      decisive: true,
    },
    {
      name: "floor",
      metric_path: "sample.opportunities",
      direction: "min",
      threshold: "150",
      unit: "count",
      status: "proposed",
      approval_reference: null,
      rationale: "synthetic",
      source: "fixture",
      decisive: false,
    },
  ]);
  assert.deepEqual(
    rows.map((row) => [row.name, row.status, row.reference, row.decisive]),
    [
      ["mme_r", "approved", "owner-ref", "decisive"],
      ["floor", "proposed", "not approved", "context"],
    ],
  );
});

test("assessment rows show each criterion outcome without a score", () => {
  const rows = criterionOutcomeRows({
    summary: {
      criteria: [
        {
          name: "mme_r",
          status: "passed",
          observed: "0.12",
          threshold: "0.10",
          reason: "synthetic",
        },
        {
          name: "floor",
          status: "not_evaluable",
          observed: null,
          threshold: "150",
        },
      ],
    },
  });
  assert.deepEqual(rows.map((row) => row.status), ["passed", "not_evaluable"]);
  assert.equal(rows[1].observed, "—");
  assert.equal(rows[1].reason, "");
});

test("multiple-testing rows stay descriptive", () => {
  const rows = multipleTestingRows({
    linked_experiments: 4,
    distinct_configurations: 2,
    recorded_variants: 3,
    family_hypotheses: 2,
    selected_after_inspection: true,
    validation_used_for_selection: false,
    oos_partition_exposed: false,
    warnings: ["synthetic warning"],
    interpretation: "descriptive only; no correction claimed",
  });
  const byLabel = Object.fromEntries(rows.map((row) => [row.label, row.value]));
  assert.equal(byLabel["Linked experiments"], "4");
  assert.equal(byLabel["Selected after inspection"], "yes");
  assert.equal(byLabel["OOS exposed"], "no");
  assert.equal(rows.some((row) => /score|rank/i.test(row.label)), false);
});
