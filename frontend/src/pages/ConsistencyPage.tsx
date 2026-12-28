import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  cancelRepeatGroup,
  createRepeatGroup,
  getRepeatGroupResults,
  listRepeatGroups,
  type ConsistencyRow,
  type RepeatGroup,
} from "../api/phase8";
import {
  listDatasets,
  listDatasetVersions,
  listEvaluatorConfigs,
  listTargets,
  listTargetVersions,
} from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { DatasetVersion, EvaluatorConfig, TargetVersion } from "../types/phase2";

export function ConsistencyPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [targetVersions, setTargetVersions] = useState<Array<{ id: string; label: string }>>([]);
  const [datasetVersions, setDatasetVersions] = useState<Array<{ id: string; label: string }>>([]);
  const [evaluatorConfigs, setEvaluatorConfigs] = useState<EvaluatorConfig[]>([]);
  const [groups, setGroups] = useState<RepeatGroup[]>([]);
  const [selectedGroup, setSelectedGroup] = useState<RepeatGroup | null>(null);
  const [rows, setRows] = useState<ConsistencyRow[]>([]);

  const [tvId, setTvId] = useState("");
  const [dvId, setDvId] = useState("");
  const [ecId, setEcId] = useState("");
  const [mode, setMode] = useState<"OFFLINE_FIXTURE" | "FINSIGHT_REPLAY" | "MOCK_AGENT_SANDBOX">(
    "MOCK_AGENT_SANDBOX"
  );
  const [repCount, setRepCount] = useState("3");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [proj, tgtResp, dsResp, ecResp, grpResp] = await Promise.all([
        getProject(projectId),
        listTargets(projectId, false),
        listDatasets(projectId, false),
        listEvaluatorConfigs(projectId),
        listRepeatGroups(projectId),
      ]);
      setProject(proj);
      setEvaluatorConfigs(ecResp.items);
      setGroups(grpResp.items);

      const tvs: Array<{ id: string; label: string }> = [];
      for (const t of tgtResp.items) {
        const vr = await listTargetVersions(t.id);
        for (const v of vr.items as TargetVersion[]) {
          tvs.push({ id: v.id, label: `[${t.target_type}] ${t.name} — ${v.version_label}` });
        }
      }
      setTargetVersions(tvs);
      if (tvs.length > 0 && !tvId) setTvId(tvs[0].id);

      const dvs: Array<{ id: string; label: string }> = [];
      for (const d of dsResp.items) {
        const vr = await listDatasetVersions(d.id);
        for (const v of vr.items as DatasetVersion[]) {
          dvs.push({ id: v.id, label: `${d.name} — v${v.version_number} (${v.case_count})` });
        }
      }
      setDatasetVersions(dvs);
      if (dvs.length > 0 && !dvId) setDvId(dvs[0].id);
      if (ecResp.items.length > 0 && !ecId) setEcId(ecResp.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load consistency groups.");
    }
  }, [projectId, tvId, dvId, ecId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      const g = await createRepeatGroup(projectId, {
        target_version_id: tvId,
        dataset_version_id: dvId,
        evaluator_config_id: ecId,
        mode,
        repetition_count: Number(repCount) || 3,
        variant_key: mode === "MOCK_AGENT_SANDBOX" ? "refund_baseline_v1" : undefined,
      });
      await loadData();
      await inspectGroup(g);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create repeat group.");
    }
  }

  async function inspectGroup(g: RepeatGroup) {
    setSelectedGroup(g);
    const data = await getRepeatGroupResults(g.id);
    setRows(data);
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            {project ? `${project.name} — Consistency Testing` : "Consistency Testing"}
          </h1>
          <p className="muted">
            Repeated-run simulated variability testing — correctness and verdict consistency are reported separately.
          </p>
        </div>
        <span className="badge badge-owner">SIMULATED VARIABILITY</span>
      </div>

      <ProjectNav projectId={projectId} />

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      <section className="card">
        <h2>Create repeated-run group</h2>
        <form className="inline-form" onSubmit={handleCreate}>
          <div className="field">
            <label htmlFor="rpt-tv">Target version</label>
            <select id="rpt-tv" value={tvId} onChange={(e) => setTvId(e.target.value)} required>
              {targetVersions.map((tv) => <option key={tv.id} value={tv.id}>{tv.label}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="rpt-dv">Dataset snapshot</label>
            <select id="rpt-dv" value={dvId} onChange={(e) => setDvId(e.target.value)} required>
              {datasetVersions.map((dv) => <option key={dv.id} value={dv.id}>{dv.label}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="rpt-ec">Evaluator config</label>
            <select id="rpt-ec" value={ecId} onChange={(e) => setEcId(e.target.value)} required>
              {evaluatorConfigs.map((ec) => <option key={ec.id} value={ec.id}>{ec.name} (v{ec.version_number})</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="rpt-mode">Mode</label>
            <select id="rpt-mode" value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
              <option value="MOCK_AGENT_SANDBOX">MOCK_AGENT_SANDBOX</option>
              <option value="FINSIGHT_REPLAY">FINSIGHT_REPLAY</option>
              <option value="OFFLINE_FIXTURE">OFFLINE_FIXTURE</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="rpt-count">Repetitions</label>
            <input id="rpt-count" type="number" min={2} max={10} value={repCount} onChange={(e) => setRepCount(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary">Launch repeat group</button>
        </form>
      </section>

      <section className="card">
        <h2>Repeat groups</h2>
        {groups.length === 0 ? (
          <div className="empty-state">No consistency groups yet.</div>
        ) : (
          <table className="members-table">
            <thead>
              <tr>
                <th>Group</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Repetitions</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((g) => (
                <tr key={g.id}>
                  <td><code>{g.id.slice(0, 8)}…</code></td>
                  <td><span className="badge badge-owner">{g.mode}</span></td>
                  <td><span className="badge">{g.status}</span></td>
                  <td>{g.repetition_count}</td>
                  <td style={{ display: "flex", gap: "0.4rem" }}>
                    <button type="button" className="btn btn-secondary" onClick={() => void inspectGroup(g)}>
                      Matrix
                    </button>
                    {(g.status === "QUEUED" || g.status === "RUNNING") && (
                      <button type="button" className="btn btn-secondary" onClick={() => void cancelRepeatGroup(g.id).then(loadData)}>
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {selectedGroup && (
        <section className="card">
          <h2>Per-case consistency matrix</h2>
          <table className="members-table">
            <thead>
              <tr>
                <th>Case</th>
                <th>Pass / Fail / Unres</th>
                <th>Pass Rate</th>
                <th>Verdict Consistency</th>
                <th>Tool Consistency</th>
                <th>P50 / P95 (ms)</th>
                <th>Critical Fails</th>
                <th>Repetitions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.case_key}>
                  <td><code>{r.case_key}</code></td>
                  <td>{r.passed} / {r.failed} / {r.unresolved}</td>
                  <td>{r.planned_pass_rate !== null ? `${(r.planned_pass_rate * 100).toFixed(1)}%` : "N/A"}</td>
                  <td>{r.verdict_consistency !== null ? `${(r.verdict_consistency * 100).toFixed(1)}%` : "N/A"}</td>
                  <td>{r.tool_selection_consistency !== null ? `${(r.tool_selection_consistency * 100).toFixed(1)}%` : "N/A"}</td>
                  <td>{r.p50_latency_ms ?? "—"} / {r.p95_latency_ms ?? "—"}</td>
                  <td>
                    <span className={`badge ${r.critical_failure_occurrences > 0 ? "badge-archived" : "badge-owner"}`}>
                      {r.critical_failure_occurrences}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap" }}>
                      {r.repetitions.map((rep) => (
                        <Link
                          key={rep.run_id}
                          to={`/projects/${projectId}/runs/${rep.run_id}`}
                          className={`badge ${rep.status === "PASSED" ? "badge-owner" : rep.status === "FAILED" ? "badge-archived" : ""}`}
                        >
                          R{rep.repetition_index}: {rep.status}
                        </Link>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
