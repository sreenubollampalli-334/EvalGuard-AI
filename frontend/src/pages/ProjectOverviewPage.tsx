import { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, Database, GitCompare, RefreshCw, Target } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { listDatasets, listTargets } from "../api/phase2";
import { listRuns } from "../api/phase3";
import { listComparisons } from "../api/phase5";
import { listMutationCampaigns } from "../api/phase8";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { Run } from "../types/phase3";
import type { Comparison } from "../types/phase5";

export function ProjectOverviewPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [targetTotal, setTargetTotal] = useState<number | null>(null);
  const [datasetTotal, setDatasetTotal] = useState<number | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runTotal, setRunTotal] = useState<number | null>(null);
  const [comparisons, setComparisons] = useState<Comparison[]>([]);
  const [comparisonTotal, setComparisonTotal] = useState<number | null>(null);
  const [mutationTotal, setMutationTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, tgts, dss, rns, cmps, muts] = await Promise.all([
        getProject(projectId),
        listTargets(projectId),
        listDatasets(projectId),
        listRuns(projectId),
        listComparisons(projectId),
        listMutationCampaigns(projectId),
      ]);
      setProject(proj);
      setTargetTotal(tgts.total);
      setDatasetTotal(dss.total);
      setRuns(rns.items);
      setRunTotal(rns.total);
      setComparisons(cmps.items);
      setComparisonTotal(cmps.total);
      setMutationTotal(muts.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load project overview.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  const latestRun = runs[0] ?? null;
  const latestSummary = latestRun?.summary ?? null;
  const passRate = latestSummary?.decided_case_pass_rate ?? null;
  const coverage = latestSummary?.evaluation_coverage ?? null;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.3rem" }}>
            {project ? `${project.name} — Overview` : "Project Overview"}
          </h1>
          <p className="muted">
            Authoritative persisted metrics for this project. Every score shows its exact scope and denominator.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={() => void load()} disabled={loading}>
          <RefreshCw size={14} aria-hidden="true" />
          Refresh
        </button>
      </div>

      <ProjectNav projectId={projectId} />

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <div className="card muted" role="status">Loading project metrics from MySQL API...</div>
      ) : (
        <>
          <section className="kpi-grid" aria-label="Project inventory counts">
            <div className="kpi-card">
              <span className="kpi-label"><Target size={12} aria-hidden="true" /> Targets</span>
              <span className="kpi-value">{targetTotal ?? "N/A"}</span>
              <span className="kpi-meta"><Link to={`/projects/${projectId}/targets`}>Manage targets</Link></span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label"><Database size={12} aria-hidden="true" /> Datasets</span>
              <span className="kpi-value">{datasetTotal ?? "N/A"}</span>
              <span className="kpi-meta"><Link to={`/projects/${projectId}/datasets`}>Manage snapshots</Link></span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label"><Activity size={12} aria-hidden="true" /> Evaluation Runs</span>
              <span className="kpi-value">{runTotal ?? "N/A"}</span>
              <span className="kpi-meta"><Link to={`/projects/${projectId}/runs`}>Open runs</Link></span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label"><GitCompare size={12} aria-hidden="true" /> Comparisons</span>
              <span className="kpi-value">{comparisonTotal ?? "N/A"}</span>
              <span className="kpi-meta"><Link to={`/projects/${projectId}/comparisons`}>Open governance</Link></span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Mutation Campaigns</span>
              <span className="kpi-value">{mutationTotal ?? "N/A"}</span>
              <span className="kpi-meta"><Link to={`/projects/${projectId}/mutations`}>View mutations</Link></span>
            </div>
          </section>

          <section className="card">
            <h2>Latest Evaluation Run Scope</h2>
            {!latestRun ? (
              <div className="empty-state">
                <p>No evaluation runs have been executed in this project yet.</p>
                <Link to={`/projects/${projectId}/runs`} className="btn btn-primary" style={{ marginTop: "0.75rem" }}>
                  Start an offline run
                </Link>
              </div>
            ) : (
              <>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1rem" }}>
                  <span className="badge badge-owner">{latestRun.mode}</span>
                  <span className="badge">{latestRun.status}</span>
                  <span className="muted">
                    Run ID: <code>{latestRun.id}</code> (single-run scope; never mixed across incompatible datasets or modes)
                  </span>
                </div>
                <div className="kpi-grid">
                  <div className="kpi-card">
                    <span className="kpi-label">Evaluation Coverage</span>
                    <span className="kpi-value">
                      {coverage !== null ? `${(coverage * 100).toFixed(1)}%` : "N/A"}
                    </span>
                    <span className="kpi-meta">
                      {latestSummary
                        ? `${latestSummary.passed_cases + latestSummary.failed_cases} decided / ${latestSummary.total_cases} total cases`
                        : "Summary unavailable"}
                    </span>
                  </div>
                  <div className="kpi-card">
                    <span className="kpi-label">Decided Pass Rate</span>
                    <span className="kpi-value">
                      {passRate !== null ? `${(passRate * 100).toFixed(1)}%` : "N/A"}
                    </span>
                    <span className="kpi-meta">
                      {latestSummary
                        ? `${latestSummary.passed_cases} passed / ${latestSummary.passed_cases + latestSummary.failed_cases} decided cases`
                        : "Summary unavailable"}
                    </span>
                  </div>
                  <div className="kpi-card">
                    <span className="kpi-label"><AlertTriangle size={12} aria-hidden="true" /> Critical Failed Assertions</span>
                    <span className="kpi-value">{latestSummary?.critical_failed_assertions ?? "N/A"}</span>
                    <span className="kpi-meta">Non-overridable gate signal</span>
                  </div>
                  <div className="kpi-card">
                    <span className="kpi-label">Unresolved / Review</span>
                    <span className="kpi-value">{latestSummary?.review_required_cases ?? "N/A"}</span>
                    <span className="kpi-meta">Separate from decided failures</span>
                  </div>
                </div>
              </>
            )}
          </section>

          <section className="card">
            <h2>Recent Evaluation Activity</h2>
            {runs.length === 0 ? (
              <p className="muted">No recent runs recorded.</p>
            ) : (
              <div className="table-scroll">
                <table className="members-table">
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Mode</th>
                      <th>Status</th>
                      <th>Cases</th>
                      <th>Critical</th>
                      <th>Coverage</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.slice(0, 8).map((r) => (
                      <tr key={r.id}>
                        <td>
                          <Link to={`/projects/${projectId}/runs/${r.id}`}>
                            <code>{r.id.slice(0, 8)}</code>
                          </Link>
                        </td>
                        <td><span className="badge">{r.mode}</span></td>
                        <td>
                          <span className={`badge ${r.status === "COMPLETED" ? "badge-success" : r.status === "FAILED" ? "badge-danger" : ""}`}>
                            {r.status}
                          </span>
                        </td>
                        <td>{r.summary ? `${r.summary.passed_cases}/${r.summary.total_cases} passed` : "N/A"}</td>
                        <td>{r.summary?.critical_failed_assertions ?? "N/A"}</td>
                        <td>{r.summary?.evaluation_coverage != null ? `${(r.summary.evaluation_coverage * 100).toFixed(0)}%` : "N/A"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {comparisons.length > 0 && (
            <section className="card">
              <h2>Recent Regression Comparisons</h2>
              <div className="table-scroll">
                <table className="members-table">
                  <thead>
                    <tr>
                      <th>Comparison</th>
                      <th>Algorithm</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisons.slice(0, 5).map((c) => (
                      <tr key={c.id}>
                        <td>
                          <Link to={`/projects/${projectId}/comparisons/${c.id}`}>
                            <code>{c.id.slice(0, 8)}</code>
                          </Link>
                        </td>
                        <td>{c.algorithm_version}</td>
                        <td>{new Date(c.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
