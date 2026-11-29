export type ValidationPartitionRole = "development" | "validation" | "test" | "oos";

export interface TemporalPartition {
  role: ValidationPartitionRole;
  start: string;
  end: string;
  context_start: string | null;
}

export interface ValidationPlanSummary {
  plan_id: string;
  plan_fingerprint: string;
  schema_version: string;
  authorization_reference: string | null;
  authorization_status: string;
  execution_state: string;
  created_at: string;
}

export interface ValidationFoldDetail {
  id: string;
  fold_index: number;
  partition: { partitions: TemporalPartition[] };
  excluded: Array<{ start: string; end: string; reason: string }>;
  warnings: string[];
  dataset_fingerprint: string;
  configuration_fingerprint: string;
  strategy_name: string;
  strategy_version: string;
  run_id: string | null;
  report_id: string | null;
  verification_status: string;
  execution_status: string;
  failure_reason: string | null;
  execution_permitted: boolean;
}

export interface ValidationAggregation {
  total_folds: number;
  executed_folds: number;
  failed_folds: number;
  unavailable_folds: number;
  unverified_folds: number;
  per_fold: Array<Record<string, unknown>>;
  net_return_min: number | null;
  net_return_median: number | null;
  net_return_max: number | null;
  net_return_dispersion: number | null;
  worst_fold_index: number | null;
  median_fold_index: number | null;
  pooled_trade_stats: Record<string, unknown> | null;
  pooling_blockers: string[];
  limitations: string[];
}

export interface ValidationPlanDetail {
  plan: ValidationPlanSummary;
  partitions: TemporalPartition[];
  folds: ValidationFoldDetail[];
  aggregation: ValidationAggregation;
  limitations: string[];
}

export interface ValidationFoldExecution {
  fold_index: number;
  state: string;
  run_id: string | null;
  report_id: string | null;
  verification_status: string;
  reason: string | null;
  warnings: string[];
  note: string;
}
