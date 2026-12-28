import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { listRuns } from "../api/phase3";
import { createComparison, listComparisons } from "../api/phase5";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { Run } from "../types/phase3";
import type { Comparison } from "../types/phase5";

export function ComparisonsPage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [comparisons, setComparisons] = useState<Comparison[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, rResp, cResp] = await Promise.all([
        getProject(projectId),
        listRuns(projectId),
        listComparisons(projectId),
      ]);
      setProject(proj);
      const finished = rResp.items.filter(
        (r) => r.status === "COMPLETED" || r.status === "FAILED" || r.status === "CANCELLED"
      );
      setRuns(finished);
      setComparisons(cResp.items);
      if (finished.length >= 2) {
        if (!baselineId) setBaselineId(finished[1].id);
        if (!candidateId) setCandidateId(finished[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load comparisons.");
    } finally {
      setLoading(false);
    }
  }, [projectId, baselineId, candidateId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canWrite =
    project != null &&
    !project.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      const comp = await createComparison(projectId, {
        baseline_run_id: baselineId,
        candidate_run_id: candidateId,
      });
      navigate(`/projects/${projectId}/comparisons/${comp.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Comparison failed.");
    }
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">
            &larr; Back to projects
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            {project ? `${project.name} — Comparisons` : "Comparisons"}
          </h1>
          <p className="muted">
            Deterministic paired-case regression analysis across immutable persisted runs.
          </p>
        </div>
      </div>

      <ProjectNav projectId={projectId} />

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {canWrite && (
        <section className="card" aria-labelledby="new-comp-heading">
          <h2 id="new-comp-heading">Compare baseline vs candidate</h2>
          <form className="inline-form" onSubmit={handleCreate}>
            <div className="field" style={{ flex: "1 1 220px" }}>
              <label htmlFor="baseline-run">Baseline run</label>
              <select
                id="baseline-run"
                value={baselineId}
                onChange={(e) => setBaselineId(e.target.value)}
                required
              >
                <option value="">Select baseline...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id.slice(0, 8)} — {r.summary?.passed_cases ?? 0}/{r.summary?.total_cases ?? 0} passed
                  </option>
                ))}
              </select>
            </div>
            <div className="field" style={{ flex: "1 1 220px" }}>
              <label htmlFor="candidate-run">Candidate run</label>
              <select
                id="candidate-run"
                value={candidateId}
                onChange={(e) => setCandidateId(e.target.value)}
                required
              >
                <option value="">Select candidate...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id.slice(0, 8)} — {r.summary?.passed_cases ?? 0}/{r.summary?.total_cases ?? 0} passed
                  </option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={!baselineId || !candidateId || baselineId === candidateId}
            >
              Run comparison
            </button>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="comp-list-heading">
        <h2 id="comp-list-heading">Comparison history</h2>
        {loading && (
          <div className="empty-state" role="status">
            Loading comparisons...
          </div>
        )}
        {!loading && comparisons.length === 0 && (
          <div className="empty-state">No comparisons yet.</div>
        )}
        {!loading && comparisons.length > 0 && (
          <table className="members-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Regressions</th>
                <th>Improvements</th>
                <th>Critical Fails</th>
                <th>Delta (pp)</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {comparisons.map((c) => {
                const s = c.immutable_summary_json;
                return (
                  <tr key={c.id}>
                    <td>
                      <code>{c.id.slice(0, 8)}…</code>
                    </td>
                    <td>
                      <span className={`badge ${s.regression_count > 0 ? "badge-archived" : ""}`}>
                        {s.regression_count}
                      </span>
                    </td>
                    <td>
                      <span className="badge badge-owner">{s.improvement_count}</span>
                    </td>
                    <td>{s.critical_failed_assertions}</td>
                    <td>
                      {s.pass_rate_delta_pp === null
                        ? "N/A"
                        : `${s.pass_rate_delta_pp > 0 ? "+" : ""}${s.pass_rate_delta_pp} pp`}
                    </td>
                    <td>
                      <Link
                        to={`/projects/${projectId}/comparisons/${c.id}`}
                        className="btn btn-secondary"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
