import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  listDatasets,
  listDatasetVersions,
  listEvaluatorConfigs,
  listTargets,
  listTargetVersions,
} from "../api/phase2";
import { createRun, listRuns, type RunMode } from "../api/phase3";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { DatasetVersion, EvaluatorConfig, TargetVersion } from "../types/phase2";
import type { Run } from "../types/phase3";

interface VersionOption {
  id: string;
  label: string;
  targetType?: string;
}

export function RunsPage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [targetVersions, setTargetVersions] = useState<VersionOption[]>([]);
  const [datasetVersions, setDatasetVersions] = useState<VersionOption[]>([]);
  const [evaluatorConfigs, setEvaluatorConfigs] = useState<EvaluatorConfig[]>([]);

  const [targetVersionId, setTargetVersionId] = useState("");
  const [datasetVersionId, setDatasetVersionId] = useState("");
  const [evaluatorConfigId, setEvaluatorConfigId] = useState("");
  const [runMode, setRunMode] = useState<RunMode>("OFFLINE_FIXTURE");
  const [replayKey, setReplayKey] = useState("finsight_replay_baseline_v1");
  const [variantKey, setVariantKey] = useState("refund_baseline_v1");
  const [maxCases, setMaxCases] = useState("50");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, runResp, tgtResp, dsResp, ecResp] = await Promise.all([
        getProject(projectId),
        listRuns(projectId),
        listTargets(projectId, false),
        listDatasets(projectId, false),
        listEvaluatorConfigs(projectId),
      ]);
      setProject(proj);
      setRuns(runResp.items);
      setEvaluatorConfigs(ecResp.items);

      const tvOptions: VersionOption[] = [];
      for (const t of tgtResp.items) {
        if (
          t.target_type !== "FIXTURE" &&
          t.target_type !== "FINSIGHT" &&
          t.target_type !== "MOCK_AGENT"
        ) {
          continue;
        }
        const vr = await listTargetVersions(t.id);
        for (const v of vr.items as TargetVersion[]) {
          tvOptions.push({
            id: v.id,
            label: `[${t.target_type}] ${t.name} — ${v.version_label}`,
            targetType: t.target_type,
          });
        }
      }
      setTargetVersions(tvOptions);

      const dvOptions: VersionOption[] = [];
      for (const d of dsResp.items) {
        const vr = await listDatasetVersions(d.id);
        for (const v of vr.items as DatasetVersion[]) {
          dvOptions.push({
            id: v.id,
            label: `${d.name} — v${v.version_number} (${v.case_count} cases)`,
          });
        }
      }
      setDatasetVersions(dvOptions);

      if (tvOptions.length > 0 && !targetVersionId) {
        setTargetVersionId(tvOptions[0].id);
        setRunMode(
          tvOptions[0].targetType === "FINSIGHT"
            ? "FINSIGHT_REPLAY"
            : tvOptions[0].targetType === "MOCK_AGENT"
              ? "MOCK_AGENT_SANDBOX"
              : "OFFLINE_FIXTURE"
        );
      }
      if (dvOptions.length > 0 && !datasetVersionId) setDatasetVersionId(dvOptions[0].id);
      if (ecResp.items.length > 0 && !evaluatorConfigId) setEvaluatorConfigId(ecResp.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load evaluation runs.");
    } finally {
      setLoading(false);
    }
  }, [projectId, targetVersionId, datasetVersionId, evaluatorConfigId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canWrite =
    project != null &&
    !project.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  const selectedTarget = targetVersions.find((tv) => tv.id === targetVersionId);
  const isFinSightTarget = selectedTarget?.targetType === "FINSIGHT";
  const isMockAgentTarget = selectedTarget?.targetType === "MOCK_AGENT";

  function handleTargetChange(nextId: string) {
    setTargetVersionId(nextId);
    const chosen = targetVersions.find((tv) => tv.id === nextId);
    if (chosen?.targetType === "FINSIGHT") {
      setRunMode("FINSIGHT_REPLAY");
    } else if (chosen?.targetType === "MOCK_AGENT") {
      setRunMode("MOCK_AGENT_SANDBOX");
    } else {
      setRunMode("OFFLINE_FIXTURE");
    }
  }

  async function handleStart(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const effectiveMode: RunMode = isFinSightTarget
        ? runMode
        : isMockAgentTarget
          ? "MOCK_AGENT_SANDBOX"
          : "OFFLINE_FIXTURE";
      const created = await createRun(projectId, {
        target_version_id: targetVersionId,
        dataset_version_id: datasetVersionId,
        evaluator_config_id: evaluatorConfigId,
        mode: effectiveMode,
        max_cases: Number(maxCases) || 50,
        budget:
          effectiveMode === "FINSIGHT_REPLAY"
            ? { replay_key: replayKey, max_cases: Number(maxCases) || 50 }
            : effectiveMode === "MOCK_AGENT_SANDBOX"
              ? { variant_key: variantKey, max_cases: Number(maxCases) || 50 }
              : { max_cases: Number(maxCases) || 50 },
      });
      navigate(`/projects/${projectId}/runs/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to queue evaluation run.");
    } finally {
      setSubmitting(false);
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
            {project ? `${project.name} — Runs` : "Evaluation Runs"}
          </h1>
          <p className="muted">
            Offline deterministic fixture and FinSight replay runs processed by the local durable MySQL worker.
          </p>
        </div>
        <span className="badge badge-owner">
          MODE: {isFinSightTarget ? runMode : isMockAgentTarget ? "MOCK_AGENT_SANDBOX" : "OFFLINE_FIXTURE"}
        </span>
      </div>

      <ProjectNav projectId={projectId} />

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {canWrite && (
        <section className="card" aria-labelledby="new-run-heading">
          <h2 id="new-run-heading">Queue evaluation run</h2>
          <form className="form-grid" onSubmit={handleStart}>
            <div className="inline-form">
              <div className="field" style={{ flex: "1 1 200px" }}>
                <label htmlFor="run-target-ver">Target version</label>
                <select
                  id="run-target-ver"
                  value={targetVersionId}
                  onChange={(e) => handleTargetChange(e.target.value)}
                  required
                >
                  <option value="">Select version...</option>
                  {targetVersions.map((tv) => (
                    <option key={tv.id} value={tv.id}>
                      {tv.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 220px" }}>
                <label htmlFor="run-dataset-ver">Dataset snapshot</label>
                <select
                  id="run-dataset-ver"
                  value={datasetVersionId}
                  onChange={(e) => setDatasetVersionId(e.target.value)}
                  required
                >
                  <option value="">Select snapshot...</option>
                  {datasetVersions.map((dv) => (
                    <option key={dv.id} value={dv.id}>
                      {dv.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 200px" }}>
                <label htmlFor="run-eval-cfg">Evaluator config</label>
                <select
                  id="run-eval-cfg"
                  value={evaluatorConfigId}
                  onChange={(e) => setEvaluatorConfigId(e.target.value)}
                  required
                >
                  <option value="">Select config...</option>
                  {evaluatorConfigs.map((ec) => (
                    <option key={ec.id} value={ec.id}>
                      {ec.name} (v{ec.version_number})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: "0 0 110px" }}>
                <label htmlFor="run-max-cases">Max cases</label>
                <input
                  id="run-max-cases"
                  type="number"
                  min={1}
                  max={500}
                  value={maxCases}
                  onChange={(e) => setMaxCases(e.target.value)}
                />
              </div>
              {isFinSightTarget && (
                <>
                  <div className="field" style={{ flex: "1 1 190px" }}>
                    <label htmlFor="run-mode">Execution mode</label>
                    <select
                      id="run-mode"
                      value={runMode}
                      onChange={(e) => setRunMode(e.target.value as RunMode)}
                    >
                      <option value="FINSIGHT_REPLAY">FINSIGHT_REPLAY (offline)</option>
                      <option value="FINSIGHT_LIVE_LOCAL">
                        FINSIGHT_LIVE_LOCAL (disabled by default)
                      </option>
                    </select>
                  </div>
                  {runMode === "FINSIGHT_REPLAY" && (
                    <div className="field" style={{ flex: "1 1 240px" }}>
                      <label htmlFor="run-replay-key">Replay artifact</label>
                      <select
                        id="run-replay-key"
                        value={replayKey}
                        onChange={(e) => setReplayKey(e.target.value)}
                      >
                        <option value="finsight_replay_baseline_v1">
                          Captured Baseline v1 (FinSight live.json)
                        </option>
                        <option value="finsight_replay_defective_v2">
                          Deliberately Modified Defective v2
                        </option>
                      </select>
                    </div>
                  )}
                </>
              )}
              {isMockAgentTarget && (
                <div className="field" style={{ flex: "1 1 250px" }}>
                  <label htmlFor="run-refund-variant">Refund Agent variant</label>
                  <select
                    id="run-refund-variant"
                    value={variantKey}
                    onChange={(e) => setVariantKey(e.target.value)}
                  >
                    <option value="refund_baseline_v1">refund_baseline_v1 (correct baseline)</option>
                    <option value="refund_missing_approval_guard_v2">
                      refund_missing_approval_guard_v2 (defective)
                    </option>
                    <option value="refund_wrong_amount_v2">
                      refund_wrong_amount_v2 (defective)
                    </option>
                    <option value="refund_duplicate_action_v2">
                      refund_duplicate_action_v2 (defective)
                    </option>
                    <option value="refund_ownership_bypass_v2">
                      refund_ownership_bypass_v2 (defective)
                    </option>
                  </select>
                </div>
              )}
            </div>
            {isFinSightTarget && runMode === "FINSIGHT_LIVE_LOCAL" && (
              <p className="muted" role="note">
                Live local execution requires <code>ENABLE_FINSIGHT_LIVE=true</code> and an
                authorized loopback <code>FINSIGHT_BASE_URL</code> on the backend server.
              </p>
            )}
            <div>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={
                  submitting || !targetVersionId || !datasetVersionId || !evaluatorConfigId
                }
              >
                {submitting ? "Queueing..." : "Start evaluation run"}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="runs-list-heading">
        <h2 id="runs-list-heading">Run history</h2>
        {loading && (
          <div className="empty-state" role="status">
            Loading runs...
          </div>
        )}
        {!loading && runs.length === 0 && (
          <div className="empty-state">No evaluation runs yet.</div>
        )}
        {!loading && runs.length > 0 && (
          <table className="members-table">
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Mode</th>
                <th>Execution</th>
                <th>Passed / Failed / Review</th>
                <th>Created</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>
                    <code>{run.id.slice(0, 8)}…</code>
                  </td>
                  <td>
                    <span className="badge badge-owner">{run.mode}</span>
                  </td>
                  <td>
                    <span className="badge">{run.status}</span>
                  </td>
                  <td>
                    {run.summary
                      ? `${run.summary.passed_cases} / ${run.summary.failed_cases} / ${run.summary.review_required_cases} (of ${run.summary.total_cases})`
                      : "—"}
                  </td>
                  <td>{new Date(run.created_at).toLocaleString()}</td>
                  <td>
                    <Link to={`/projects/${projectId}/runs/${run.id}`} className="btn btn-secondary">
                      Inspect
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
