import type {
  HypothesisAssessmentDetail,
  HypothesisCriterion,
  MultipleTestingView,
} from "../types/hypothesis";

export function criterionRows(criteria: HypothesisCriterion[]) {
  return criteria.map((criterion) => ({
    name: criterion.name,
    rule: `${criterion.direction} ${criterion.threshold} ${criterion.unit}`,
    status: criterion.status,
    reference: criterion.approval_reference ?? "not approved",
    decisive: criterion.decisive ? "decisive" : "context",
    rationale: criterion.rationale,
  }));
}

export function criterionOutcomeRows(assessment: HypothesisAssessmentDetail) {
  const criteria = assessment.summary.criteria;
  if (!Array.isArray(criteria)) return [];
  return criteria.map((item) => {
    const row = item as Record<string, unknown>;
    return {
      name: String(row.name ?? "criterion"),
      status: String(row.status ?? "unavailable"),
      observed: row.observed === null || row.observed === undefined ? "—" : String(row.observed),
      threshold: String(row.threshold ?? "—"),
      reason: String(row.reason ?? ""),
    };
  });
}

export function multipleTestingRows(diagnostics: MultipleTestingView) {
  return [
    { label: "Linked experiments", value: String(diagnostics.linked_experiments) },
    { label: "Distinct configurations", value: String(diagnostics.distinct_configurations) },
    { label: "Recorded variants", value: String(diagnostics.recorded_variants) },
    { label: "Hypotheses in family", value: String(diagnostics.family_hypotheses) },
    {
      label: "Selected after inspection",
      value: diagnostics.selected_after_inspection ? "yes" : "no",
    },
    {
      label: "Validation used for selection",
      value: diagnostics.validation_used_for_selection ? "yes" : "no",
    },
    { label: "OOS exposed", value: diagnostics.oos_partition_exposed ? "yes" : "no" },
  ];
}
