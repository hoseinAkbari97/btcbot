export type HypothesisStatus =
  | "draft"
  | "ready_for_experiment"
  | "testing"
  | "supported"
  | "contradicted"
  | "inconclusive"
  | "archived";

export interface HypothesisSummary {
  hypothesis_id: string;
  current_version: number;
  status: HypothesisStatus;
  research_family: string;
  latest_fingerprint: string;
  created_at: string;
  updated_at: string;
}

export interface HypothesisCriterion {
  name: string;
  metric_path: string;
  direction: "min" | "max" | "within";
  threshold: string;
  unit: string;
  status: "proposed" | "approved";
  approval_reference: string | null;
  rationale: string;
  source: string;
  decisive: boolean;
}

export interface HypothesisDefinition {
  title: string;
  statement: string;
  market: string;
  instrument_scope: string;
  timeframe: string;
  regime_condition: string;
  expected_behavior: string;
  mechanism: string;
  expected_holding_period: string;
  entry_assumptions: string;
  exit_assumptions: string;
  expected_direction: string;
  expected_performance: string;
  cost_assumptions: string;
  risk_assumptions: string;
  supporting_observations: string;
  known_counterarguments: string;
  failure_conditions: string;
  research_family: string;
  criteria: HypothesisCriterion[];
  alternative_explanations: Array<{
    kind: string;
    description: string;
    distinguishing_experiment: string;
  }>;
  selection_disclosure: {
    variants_tested: number;
    selected_after_inspection: boolean;
    validation_used_for_selection: boolean;
    oos_partition_exposed: boolean;
    note: string;
  };
  created_at: string;
}

export interface HypothesisVersionDetail {
  version: number;
  definition_fingerprint: string;
  previous_fingerprint: string | null;
  change_rationale: string;
  created_at: string;
  definition: Record<string, unknown>;
}

export interface HypothesisLinkDetail {
  id: string;
  hypothesis_version: number;
  definition_fingerprint: string;
  kind: string;
  experiment_id: string | null;
  validation_plan_id: string | null;
  validation_fold_id: string | null;
  run_id: string | null;
  report_id: string | null;
  configuration_fingerprint: string | null;
  dataset_fingerprint: string | null;
  verification_status: string;
  execution_status: string;
  notes: string;
  created_at: string;
}

export interface HypothesisEventDetail {
  id: string;
  from_status: HypothesisStatus | null;
  to_status: HypothesisStatus;
  reason: string;
  assessment_id: string | null;
  evidence_fingerprint: string | null;
  created_at: string;
}

export interface HypothesisAssessmentDetail {
  id: string;
  hypothesis_version: number;
  criteria_fingerprint: string;
  input_fingerprint: string;
  outcome: string;
  summary: Record<string, unknown>;
  summary_digest: string;
  created_at: string;
  is_stale: boolean;
}

export interface MultipleTestingView {
  linked_experiments: number;
  distinct_configurations: number;
  recorded_variants: number;
  family_hypotheses: number;
  selected_after_inspection: boolean;
  validation_used_for_selection: boolean;
  oos_partition_exposed: boolean;
  warnings: string[];
  interpretation: string;
}

export interface HypothesisDetailResponse {
  summary: HypothesisSummary;
  definition: HypothesisDefinition;
  versions: HypothesisVersionDetail[];
  links: HypothesisLinkDetail[];
  events: HypothesisEventDetail[];
  assessments: HypothesisAssessmentDetail[];
  multiple_testing: MultipleTestingView;
  limitations: string[];
}

export interface HypothesisListResponse {
  hypotheses: HypothesisSummary[];
  limit: number;
  has_more: boolean;
}
