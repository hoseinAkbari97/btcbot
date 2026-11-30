import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { criterionOutcomeRows, criterionRows, multipleTestingRows } from "../lib/hypothesis-view";
import { formatUtc } from "../lib/validation-view";
import { getHypothesis, listHypotheses } from "../services/api";
import type {
  HypothesisDetailResponse,
  HypothesisLinkDetail,
  HypothesisSummary,
} from "../types/hypothesis";

function verificationLabel(link: HypothesisLinkDetail): string {
  return `${link.verification_status} · ${link.execution_status}`;
}

export function Hypotheses() {
  const [hypotheses, setHypotheses] = useState<HypothesisSummary[]>([]);
  const [detail, setDetail] = useState<HypothesisDetailResponse | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async (hypothesisId?: string) => {
    try {
      const listed = await listHypotheses(50);
      setHypotheses(listed.hypotheses);
      const selected = hypothesisId ?? listed.hypotheses[0]?.hypothesis_id;
      setDetail(selected ? await getHypothesis(selected) : null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const select = async (hypothesisId: string) => {
    setError("");
    try {
      setDetail(await getHypothesis(hypothesisId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  };

  const linkedExperimentIds = [
    ...new Set(
      (detail?.links ?? [])
        .map((link) => link.experiment_id)
        .filter((id): id is string => Boolean(id)),
    ),
  ];

  return (
    <main className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">STAGE 3J · STRUCTURED RESEARCH</span>
          <h1>Hypotheses</h1>
        </div>
        <div className="research-badge">EVIDENCE ≠ PROFITABILITY</div>
      </header>

      {error && <div className="experiment-alert error">{error}</div>}

      <div className="validation-layout">
        <section className="panel validation-plans">
          <h2>Versioned hypotheses</h2>
          <p className="experiment-hint">
            Selection shows recorded state only. Status is a lifecycle label, not a certificate.
          </p>
          {hypotheses.length === 0 && (
            <p className="experiment-hint">No hypotheses recorded.</p>
          )}
          {hypotheses.map((hypothesis) => (
            <button
              type="button"
              key={hypothesis.hypothesis_id}
              className={`validation-plan-row${
                detail?.summary.hypothesis_id === hypothesis.hypothesis_id ? " selected" : ""
              }`}
              onClick={() => void select(hypothesis.hypothesis_id)}
            >
              <strong>{hypothesis.hypothesis_id.slice(0, 16)}…</strong>
              <span>{hypothesis.status}</span>
              <small>version {hypothesis.current_version} · {hypothesis.research_family}</small>
            </button>
          ))}
        </section>

        {detail && (
          <section className="panel validation-detail">
            <h2>{detail.definition.title}</h2>
            <p className="experiment-hint">Synthetic fixtures are never presented as real research evidence.</p>
            <div className="metric-grid">
              <div className="metric-card">
                <span>Lifecycle status</span>
                <strong>{detail.summary.status}</strong>
              </div>
              <div className="metric-card">
                <span>Current version</span>
                <strong>{detail.summary.current_version}</strong>
              </div>
              <div className="metric-card">
                <span>Definition fingerprint</span>
                <strong>{detail.summary.latest_fingerprint.slice(0, 16)}…</strong>
              </div>
              <div className="metric-card">
                <span>Updated</span>
                <strong>{formatUtc(detail.summary.updated_at)}</strong>
              </div>
            </div>

            <h3>Frozen statement</h3>
            <p className="experiment-hint">{detail.definition.statement}</p>
            <p className="experiment-hint">{detail.definition.mechanism}</p>

            <h3>Criteria (proposed vs approved)</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Rule</th>
                  <th>Status</th>
                  <th>Approval reference</th>
                  <th>Role</th>
                  <th>Rationale</th>
                </tr>
              </thead>
              <tbody>
                {criterionRows(detail.definition.criteria).map((row) => (
                  <tr key={row.name}>
                    <td>{row.name}</td>
                    <td>{row.rule}</td>
                    <td>{row.status}</td>
                    <td>{row.reference}</td>
                    <td>{row.decisive}</td>
                    <td>{row.rationale}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h3>Evidence links</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Link</th>
                  <th>Kind</th>
                  <th>Version</th>
                  <th>Verification · execution</th>
                  <th>Artifact</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {detail.links.map((link) => (
                  <tr key={link.id}>
                    <td>{link.id.slice(0, 12)}…</td>
                    <td>{link.kind}</td>
                    <td>{link.hypothesis_version}</td>
                    <td>{verificationLabel(link)}</td>
                    <td>
                      {link.experiment_id ?? link.validation_plan_id ?? link.validation_fold_id ??
                        link.run_id ??
                        link.report_id ??
                        "—"}
                    </td>
                    <td>{link.notes || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h3>Compare linked experiments</h3>
            {linkedExperimentIds.length >= 2 ? (
              <Link to={`/experiments/compare?ids=${linkedExperimentIds.join(",")}`}>
                Compare {linkedExperimentIds.length} experiments testing this hypothesis
              </Link>
            ) : (
              <p className="experiment-hint">
                At least two linked experiments are required for comparison.
              </p>
            )}

            <h3>Assessments (transparent criteria)</h3>
            {detail.assessments.map((assessment) => (
              <div key={assessment.id} className="panel hypothesis-assessment">
                <strong>{assessment.outcome}</strong>
                <span>{assessment.is_stale ? "stale input" : "current input"}</span>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Criterion</th>
                      <th>Status</th>
                      <th>Observed</th>
                      <th>Threshold</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {criterionOutcomeRows(assessment).map((row, index) => (
                      <tr key={`${row.name}-${index}`}>
                        <td>{row.name}</td>
                        <td>{row.status}</td>
                        <td>{row.observed}</td>
                        <td>{row.threshold}</td>
                        <td>{row.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}

            <h3>Multiple-testing disclosure</h3>
            <div className="metric-grid">
              {multipleTestingRows(detail.multiple_testing).map((row) => (
                <div className="metric-card" key={row.label}>
                  <span>{row.label}</span>
                  <strong>{row.value}</strong>
                </div>
              ))}
            </div>
            {detail.multiple_testing.warnings.map((warning) => (
              <div className="experiment-alert warning" key={warning}>
                {warning}
              </div>
            ))}
            <p className="experiment-hint">{detail.multiple_testing.interpretation}</p>

            <h3>Lifecycle events</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>From</th>
                  <th>To</th>
                  <th>Reason</th>
                  <th>Assessment</th>
                </tr>
              </thead>
              <tbody>
                {detail.events.map((event) => (
                  <tr key={event.id}>
                    <td>{event.from_status ?? "—"}</td>
                    <td>{event.to_status}</td>
                    <td>{event.reason}</td>
                    <td>{event.assessment_id?.slice(0, 12) ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {detail.limitations.map((limitation) => (
              <div className="experiment-alert warning" key={limitation}>
                {limitation}
              </div>
            ))}
          </section>
        )}
      </div>
    </main>
  );
}
