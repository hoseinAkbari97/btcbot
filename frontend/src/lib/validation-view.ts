import type {
  ValidationAggregation,
  ValidationFoldDetail,
  ValidationPartitionRole,
} from "../types/validation";

export interface LabelValue {
  label: string;
  value: string;
}

/** Human-readable states; no state is inferred from the presence of data. */
export function stateLabel(state: string): string {
  const labels: Record<string, string> = {
    plan_created: "Plan created",
    development_execution_completed: "Development executed",
    validation_execution_completed: "Validation executed",
    oos_authorized: "OOS authorized (not executed)",
    oos_execution_completed: "OOS executed",
    oos_result_verified: "OOS verified",
    not_authorized: "Not authorized",
    not_verifiable: "Not verifiable",
    unavailable: "Unavailable",
    authorized: "Authorized",
    completed: "Completed",
    failed: "Failed",
    new: "Not started",
    prepared: "Prepared",
    executed: "Executed",
  };
  return labels[state] ?? state;
}

export function formatUtc(value: string | null | undefined): string {
  if (!value) return "—";
  const time = Date.parse(value);
  return Number.isNaN(time) ? "—" : new Date(time).toISOString().replace(".000Z", "Z");
}

export function formatFraction(value: number | null | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(2)}%`;
}

export function foldRole(fold: ValidationFoldDetail): ValidationPartitionRole | "unknown" {
  const roles = fold.partition?.partitions?.map((item) => item.role) ?? [];
  const order: ValidationPartitionRole[] = ["development", "test", "validation", "oos"];
  const ranked = roles.filter((role): role is ValidationPartitionRole =>
    order.includes(role),
  );
  return ranked.length === 0
    ? "unknown"
    : ranked.reduce((winner, role) =>
        order.indexOf(role) > order.indexOf(winner) ? role : winner,
      );
}

/** Aggregation facts only; ratios are never averaged into a headline score. */
export function aggregationRows(aggregation: ValidationAggregation): LabelValue[] {
  return [
    { label: "Total folds", value: String(aggregation.total_folds ?? 0) },
    { label: "Executed", value: String(aggregation.executed_folds ?? 0) },
    { label: "Failed", value: String(aggregation.failed_folds ?? 0) },
    { label: "Unavailable", value: String(aggregation.unavailable_folds ?? 0) },
    { label: "Unverified", value: String(aggregation.unverified_folds ?? 0) },
    { label: "Worst fold", value: formatFraction(aggregation.net_return_min) },
    { label: "Median fold", value: formatFraction(aggregation.net_return_median) },
    { label: "Best fold", value: formatFraction(aggregation.net_return_max) },
    { label: "Dispersion", value: formatFraction(aggregation.net_return_dispersion) },
    {
      label: "Pooled trades",
      value: aggregation.pooled_trade_stats
        ? String(
            (aggregation.pooled_trade_stats as { trade_count?: unknown }).trade_count ??
              "—",
          )
        : "Blocked",
    },
  ];
}

export function foldWarnings(fold: ValidationFoldDetail): string[] {
  const warnings = [...(fold.warnings ?? [])];
  if (fold.failure_reason) warnings.push(fold.failure_reason);
  if (fold.execution_status === "not_authorized") {
    warnings.push("No matching active authorization; no partition data was read.");
  }
  if (fold.verification_status === "unavailable") {
    warnings.push("No integrity verification evidence for this fold.");
  }
  return warnings;
}
