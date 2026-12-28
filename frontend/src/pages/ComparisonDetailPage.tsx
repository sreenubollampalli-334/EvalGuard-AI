import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  createReleaseDecision,
  createReport,
  downloadReportContent,
  getComparison,
  listComparisonCases,
  listReleaseDecisions,
  listReleasePolicies,
  signOffDecision,
} from "../api/phase5";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type {
  Comparison,
  ComparisonCaseResult,
  RegressionClassification,
  ReleaseDecision,
  ReleasePolicy,
} from "../types/phase5";

function fmtPct(v: number | null): string {
  return v === null ? "N/A" : `${(v * 100).toFixed(1)}%`;
}

export function ComparisonDetailPage() {
  const { projectId = "", comparisonId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [comp, setComp] = useState<Comparison | null>(null);
  const [cases, setCases] = useState<ComparisonCaseResult[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [policies, setPolicies] = useState<ReleasePolicy[]>([]);
  const [selectedPolicyId, setSelectedPolicyId] = useState("");
  const [decisions, setDecisions] = useState<ReleaseDecision[]>([]);
  const [signOffReason, setSignOffReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, c, cCases, pols, decs] = await Promise.all([
        getProject(projectId),
        getComparison(comparisonId),
        listComparisonCases(comparisonId, (filter as RegressionClassification) || undefined),
        listReleasePolicies(projectId),
        listReleaseDecisions(comparisonId),
      ]);
      setProject(proj);
      setComp(c);
      setCases(cCases.items);
      setPolicies(pols.items);
      setDecisions(decs);
      if (pols.items.length > 0 && !selectedPolicyId) setSelectedPolicyId(pols.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load comparison.");
    } finally {
      setLoading(false);
    }
  }, [projectId, comparisonId, filter, selectedPolicyId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleEvaluateGate() {
    setError(null);
    setNotice(null);
    try {
      await createReleaseDecision(comparisonId, selectedPolicyId);
      setNotice("Release gate decision recorded.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gate evaluation failed.");
    }
  }

  async function handleSignOff(decisionId: string, status: "APPROVED" | "REJECTED") {
    setError(null);
    setNotice(null);
    try {
      await signOffDecision(decisionId, {
        sign_off_status: status,
        reason: signOffReason.trim() || `Sign-off recorded as ${status}.`,
      });
      setSignOffReason("");
      setNotice(`Decision signed off as ${status}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-off failed.");
    }
  }

  async function handleExport(format: "json" | "html") {
    setError(null);
    setNotice(null);
    try {
      const latestDecId = decisions[0]?.id;
      const rep = await createReport(comparisonId, { format, release_decision_id: latestDecId });
      const { text, filename } = await downloadReportContent(rep.id);
      setNotice(`Generated immutable ${format.toUpperCase()} report ${filename} (SHA-256: ${rep.content_hash.slice(0, 12)}…, ${text.length} bytes).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Report export failed.");
    }
  }

  if (loading) {
    return (
      <div className="card empty-state" role="status">
        Loading comparison...
      </div>
    );
  }

  if (!comp) {
    return (
      <div className="card stack">
        <div className="alert alert-error" role="alert">
          {error || "Comparison not found."}
        </div>
        <Link to={`/projects/${projectId}/comparisons`} className="btn btn-secondary">
          Back to comparisons
        </Link>
      </div>
    );
  }

  const s = comp.immutable_summary_json;
  const basePct = (s.baseline_decided_pass_rate ?? 0) * 100;
  const candPct = (s.candidate_decided_pass_rate ?? 0) * 100;
  const canSignOff = project?.my_role === "OWNER" || project?.my_role === "REVIEWER";
  const canWrite = project?.my_role === "OWNER" || project?.my_role === "DEVELOPER";

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to={`/projects/${projectId}/comparisons`} className="muted">
            &larr; Back to comparisons
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            Comparison <code>{comp.id.slice(0, 8)}</code>
          </h1>
          <p className="muted">
            Baseline <code>{comp.baseline_run_id.slice(0, 8)}</code> vs Candidate{" "}
            <code>{comp.candidate_run_id.slice(0, 8)}</code> · Algorithm {comp.algorithm_version}
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button type="button" className="btn btn-secondary" onClick={() => void handleExport("json")}>
            Export JSON
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => void handleExport("html")}>
            Export HTML
          </button>
        </div>
      </div>

      <ProjectNav projectId={projectId} />

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="alert alert-success" role="status">
          {notice}
        </div>
      )}

      <section className="card" aria-labelledby="comp-summary-heading">
        <h2 id="comp-summary-heading">Baseline vs Candidate Pass Rate & Summary</h2>
        <svg
          role="img"
          aria-label={`Baseline pass rate ${basePct.toFixed(1)} percent versus Candidate ${candPct.toFixed(1)} percent`}
          width="100%"
          height="92"
          viewBox="0 0 500 92"
          style={{ maxWidth: "560px", display: "block", marginBottom: "1rem" }}
        >
          <text x="0" y="22" fontSize="13" fill="currentColor">Baseline</text>
          <rect x="90" y="8" width="320" height="22" rx="4" fill="#d7dee8" />
          <rect x="90" y="8" width={Math.max(0, (basePct / 100) * 320)} height="22" rx="4" fill="#10243c" />
          <text x="420" y="24" fontSize="13" fontWeight="700" fill="currentColor">{fmtPct(s.baseline_decided_pass_rate)}</text>

          <text x="0" y="64" fontSize="13" fill="currentColor">Candidate</text>
          <rect x="90" y="50" width="320" height="22" rx="4" fill="#d7dee8" />
          <rect x="90" y="50" width={Math.max(0, (candPct / 100) * 320)} height="22" rx="4" fill="#087f80" />
          <text x="420" y="66" fontSize="13" fontWeight="700" fill="currentColor">{fmtPct(s.candidate_decided_pass_rate)}</text>
        </svg>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
            gap: "0.75rem",
          }}
        >
          <div>
            <div className="muted">Regressions</div>
            <strong>{s.regression_count}</strong>
          </div>
          <div>
            <div className="muted">Improvements</div>
            <strong>{s.improvement_count}</strong>
          </div>
          <div>
            <div className="muted">Unchanged pass</div>
            <strong>{s.unchanged_pass_count}</strong>
          </div>
          <div>
            <div className="muted">Critical failed</div>
            <strong>{s.critical_failed_assertions}</strong>
          </div>
          <div>
            <div className="muted">New critical fails</div>
            <strong>{s.newly_introduced_critical_failures}</strong>
          </div>
          <div>
            <div className="muted">Delta</div>
            <strong>
              {s.pass_rate_delta_pp === null ? "N/A" : `${s.pass_rate_delta_pp > 0 ? "+" : ""}${s.pass_rate_delta_pp} pp`}
            </strong>
          </div>
          <div>
            <div className="muted">Candidate coverage</div>
            <strong>{fmtPct(s.candidate_evaluation_coverage)}</strong>
          </div>
        </div>
      </section>

      <section className="card" aria-labelledby="gate-heading">
        <h2 id="gate-heading">Release gate decision</h2>
        {canWrite && policies.length > 0 && (
          <div className="inline-form" style={{ marginBottom: "1rem" }}>
            <div className="field" style={{ flex: "1 1 240px" }}>
              <label htmlFor="gate-policy">Release policy</label>
              <select
                id="gate-policy"
                value={selectedPolicyId}
                onChange={(e) => setSelectedPolicyId(e.target.value)}
              >
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} (v{p.version_number})
                  </option>
                ))}
              </select>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => void handleEvaluateGate()}>
              Evaluate release gate
            </button>
          </div>
        )}
        {decisions.length === 0 ? (
          <div className="empty-state">No release gate decision recorded yet.</div>
        ) : (
          decisions.map((d) => (
            <div key={d.id} className="card" style={{ marginBottom: "0.75rem" }}>
              <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                <span
                  className={`badge ${
                    d.recommendation === "NO_GO"
                      ? "badge-archived"
                      : d.recommendation === "ELIGIBLE"
                        ? "badge-owner"
                        : ""
                  }`}
                >
                  Gate: {d.recommendation}
                </span>
                <span className="badge">Sign-off: {d.sign_off_status}</span>
              </div>
              <ul style={{ margin: "0.5rem 0", paddingLeft: "1.2rem", fontSize: "0.9rem" }}>
                {d.reasons_json.map((r, idx) => (
                  <li key={idx}>
                    <strong>{r.rule}</strong> ({r.status}): {r.message}
                  </li>
                ))}
              </ul>
              {canSignOff && d.sign_off_status === "NOT_APPROVED" && (
                <div className="inline-form">
                  <input
                    type="text"
                    placeholder="Sign-off rationale"
                    aria-label="Sign-off rationale"
                    value={signOffReason}
                    onChange={(e) => setSignOffReason(e.target.value)}
                    style={{ flex: "1 1 200px", padding: "0.45rem 0.65rem", borderRadius: "6px", border: "1px solid var(--color-border)" }}
                  />
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleSignOff(d.id, "APPROVED")}
                  >
                    Approve release
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={() => void handleSignOff(d.id, "REJECTED")}
                  >
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </section>

      <section className="card" aria-labelledby="paired-cases-heading">
        <div className="page-header" style={{ marginBottom: "1rem" }}>
          <h2 id="paired-cases-heading">Paired cases & failure attribution</h2>
          <select
            aria-label="Filter paired cases by classification"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            style={{ padding: "0.4rem 0.6rem", borderRadius: "6px", border: "1px solid var(--color-border)" }}
          >
            <option value="">All classifications</option>
            <option value="REGRESSION">REGRESSION</option>
            <option value="IMPROVEMENT">IMPROVEMENT</option>
            <option value="UNCHANGED_PASS">UNCHANGED_PASS</option>
            <option value="UNCHANGED_FAIL">UNCHANGED_FAIL</option>
            <option value="COVERAGE_REGRESSION">COVERAGE_REGRESSION</option>
            <option value="COVERAGE_RECOVERY">COVERAGE_RECOVERY</option>
          </select>
        </div>
        <table className="members-table">
          <thead>
            <tr>
              <th>Case</th>
              <th>Baseline</th>
              <th>Candidate</th>
              <th>Classification</th>
              <th>Attribution</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((c) => {
              const key = c.sanitized_evidence_difference.case_key ?? c.test_case_id.slice(0, 8);
              const attrs = c.sanitized_evidence_difference.attributions ?? [];
              return (
                <tr key={c.id}>
                  <td>
                    <code>{key}</code>
                  </td>
                  <td>{c.baseline_status ?? "—"}</td>
                  <td>{c.candidate_status ?? "—"}</td>
                  <td>
                    <span
                      className={`badge ${
                        c.classification === "REGRESSION"
                          ? "badge-archived"
                          : c.classification === "IMPROVEMENT"
                            ? "badge-owner"
                            : ""
                      }`}
                    >
                      {c.classification}
                    </span>
                  </td>
                  <td style={{ fontSize: "0.84rem" }}>
                    {attrs.length > 0 ? attrs.map((a) => `${a.category} (${a.severity})`).join(", ") : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </div>
  );
}
