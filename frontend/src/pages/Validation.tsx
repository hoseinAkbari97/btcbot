import { useCallback, useEffect, useState } from "react";

import {
  executeValidationFold,
  getValidationPlan,
  listValidationPlans,
} from "../services/api";
import {
  aggregationRows,
  foldRole,
  foldWarnings,
  formatFraction,
  formatUtc,
  stateLabel,
} from "../lib/validation-view";
import type {
  ValidationFoldDetail,
  ValidationPlanDetail,
  ValidationPlanSummary,
} from "../types/validation";

export function Validation() {
  const [plans, setPlans] = useState<ValidationPlanSummary[]>([]);
  const [detail, setDetail] = useState<ValidationPlanDetail | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyFold, setBusyFold] = useState<string | null>(null);

  const refresh = useCallback(async (planId?: string) => {
    try {
      const listed = await listValidationPlans();
      setPlans(listed.plans);
      if (planId) {
        setDetail(await getValidationPlan(planId));
      } else {
        setDetail(listed.plans.length > 0 ? await getValidationPlan(listed.plans[0].plan_id) : null);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const select = async (planId: string) => {
    setError("");
    try {
      setDetail(await getValidationPlan(planId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  };

  const execute = async (fold: ValidationFoldDetail) => {
    setBusyFold(fold.id);
    setError("");
    setNotice("");
    try {
      const outcome = await executeValidationFold(fold.id);
      setNotice(`${stateLabel(outcome.state)} · ${outcome.reason ?? "no reason recorded"}`);
      if (detail) await refresh(detail.plan.plan_id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusyFold(null);
    }
  };

  return (
    <main className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">STAGE 3I · TEMPORAL VALIDATION</span>
          <h1>Validation plans</h1>
        </div>
        <div className="research-badge">OOS LOCKED · NO LIVE EXECUTION</div>
      </header>

      {error && <div className="experiment-alert error">{error}</div>}
      {notice && <div className="experiment-alert notice">{notice}</div>}

      <div className="validation-layout">
        <section className="panel validation-plans">
          <h2>Frozen plans</h2>
          <p className="experiment-hint">
            Plans are immutable. Selection shows recorded state only; it never grants access.
          </p>
          {plans.length === 0 && <p className="experiment-hint">No validation plans recorded.</p>}
          {plans.map((plan) => (
            <button
              type="button"
              key={plan.plan_id}
              className={`validation-plan-row${detail?.plan.plan_id === plan.plan_id ? " selected" : ""}`}
              onClick={() => void select(plan.plan_id)}
            >
              <strong>{plan.plan_id}</strong>
              <span>{stateLabel(plan.execution_state)}</span>
              <small>{plan.authorization_status}</small>
            </button>
          ))}
        </section>

        {detail && (
          <section className="panel validation-detail">
            <h2>Plan detail</h2>
            <div className="metric-grid">
              <div className="metric-card">
                <span>Plan fingerprint</span>
                <strong>{detail.plan.plan_fingerprint.slice(0, 16)}…</strong>
              </div>
              <div className="metric-card">
                <span>Authorization</span>
                <strong>{detail.plan.authorization_status}</strong>
              </div>
              <div className="metric-card">
                <span>Execution state</span>
                <strong>{stateLabel(detail.plan.execution_state)}</strong>
              </div>
              <div className="metric-card">
                <span>Created</span>
                <strong>{formatUtc(detail.plan.created_at)}</strong>
              </div>
            </div>

            <h3>Ordered partitions</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Evaluated start (inclusive)</th>
                  <th>Evaluated end (exclusive)</th>
                  <th>Warm-up context</th>
                </tr>
              </thead>
              <tbody>
                {detail.partitions.map((partition, index) => (
                  <tr key={`${partition.role}-${index}`}>
                    <td>{partition.role}</td>
                    <td>{formatUtc(partition.start)}</td>
                    <td>{formatUtc(partition.end)}</td>
                    <td>{formatUtc(partition.context_start)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h3>Fold aggregation</h3>
            <div className="metric-grid">
              {aggregationRows(detail.aggregation).map((row) => (
                <div className="metric-card" key={row.label}>
                  <span>{row.label}</span>
                  <strong>{row.value}</strong>
                </div>
              ))}
            </div>
            {detail.aggregation.pooling_blockers.map((blocker) => (
              <div className="experiment-alert warning" key={blocker}>
                Pooling blocked: {blocker}
              </div>
            ))}
            {[...detail.aggregation.limitations, ...detail.limitations].map((item) => (
              <div className="experiment-alert warning" key={item}>
                {item}
              </div>
            ))}

            <h3>Folds</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Fold</th>
                  <th>Role</th>
                  <th>Dataset fingerprint</th>
                  <th>Execution</th>
                  <th>Verification</th>
                  <th>Net return</th>
                  <th>Warnings</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {detail.folds.map((fold) => (
                  <tr key={fold.id}>
                    <td>{fold.fold_index}</td>
                    <td>{foldRole(fold)}</td>
                    <td>{fold.dataset_fingerprint.slice(0, 12)}</td>
                    <td>{stateLabel(fold.execution_status)}</td>
                    <td>{stateLabel(fold.verification_status)}</td>
                    <td>
                      {formatFraction(
                        detail.aggregation.per_fold.find(
                          (item) => item.fold_index === fold.fold_index,
                        )?.net_return_on_capital as number | null | undefined,
                      )}
                    </td>
                    <td>
                      {foldWarnings(fold).length === 0
                        ? "—"
                        : foldWarnings(fold).join("; ")}
                    </td>
                    <td>
                      {fold.execution_permitted && fold.execution_status !== "completed" ? (
                        <button
                          type="button"
                          disabled={busyFold === fold.id}
                          onClick={() => void execute(fold)}
                        >
                          Execute permitted partition
                        </button>
                      ) : (
                        "Not permitted"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </div>
    </main>
  );
}
