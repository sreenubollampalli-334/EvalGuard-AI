import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  createRubric,
  listCalibrations,
  listRubrics,
  runCalibration,
  type CalibrationRun,
  type RubricVersion,
} from "../api/phase9";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";

function pct(v: number | null): string {
  return v === null ? "N/A" : `${(v * 100).toFixed(1)}%`;
}

export function AdvancedEvalPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [rubrics, setRubrics] = useState<RubricVersion[]>([]);
  const [calibrations, setCalibrations] = useState<CalibrationRun[]>([]);
  const [selectedCal, setSelectedCal] = useState<CalibrationRun | null>(null);

  const [rubKey, setRubKey] = useState("rag_groundedness");
  const [rubName, setRubName] = useState("RAG Groundedness Rubric");
  const [minPass, setMinPass] = useState("3.0");
  const [calRubricId, setCalRubricId] = useState("");
  const [calDataset, setCalDataset] = useState<"CALIBRATION_DEV" | "HELD_OUT">("CALIBRATION_DEV");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [proj, rList, cList] = await Promise.all([
        getProject(projectId),
        listRubrics(projectId),
        listCalibrations(projectId),
      ]);
      setProject(proj);
      setRubrics(rList);
      setCalibrations(cList);
      if (rList.length > 0 && !calRubricId) setCalRubricId(rList[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load advanced evaluation data.");
    }
  }, [projectId, calRubricId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreateRubric(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      await createRubric(projectId, {
        rubric_key: rubKey,
        name: rubName,
        min_pass_score: Number(minPass) || 3.0,
        dimensions: [
          { key: "factual_support", label: "Factual Support", description: "Claims supported by retrieved excerpts (0-4)." },
          { key: "citation_support", label: "Citation Support", description: "Citations accurately support linked claims (0-4)." },
          { key: "answer_relevance", label: "Answer Relevance", description: "Directly addresses the asked question (0-4)." },
        ],
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to register rubric.");
    }
  }

  async function handleRunCalibration(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      const created = await runCalibration(projectId, {
        rubric_version_id: calRubricId,
        judge_mode: "SIMULATED_FIXTURE",
        dataset_label: calDataset,
      });
      setSelectedCal(created);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to run calibration.");
    }
  }

  const labels = ["PASS", "FAIL", "REVIEW_REQUIRED"] as const;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            {project ? `${project.name} — Advanced AI Evaluation` : "Advanced AI Evaluation"}
          </h1>
          <p className="muted">
            Layered evaluation: Layer 1 deterministic failures can never be overridden by a qualitative judge.
          </p>
        </div>
        <span className="badge badge-owner">JUDGE: SIMULATED_FIXTURE (LIVE DISABLED)</span>
      </div>

      <ProjectNav projectId={projectId} />

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      <section className="card">
        <h2>Register qualitative evaluation rubric (0–4 scale)</h2>
        <form className="inline-form" onSubmit={handleCreateRubric}>
          <div className="field">
            <label htmlFor="rub-key">Rubric key</label>
            <input id="rub-key" value={rubKey} onChange={(e) => setRubKey(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="rub-name">Name</label>
            <input id="rub-name" value={rubName} onChange={(e) => setRubName(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="rub-min">Min pass score</label>
            <input id="rub-min" type="number" step="0.5" min={0} max={4} value={minPass} onChange={(e) => setMinPass(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary">Register rubric</button>
        </form>
        {rubrics.length > 0 && (
          <table className="members-table" style={{ marginTop: "1rem" }}>
            <thead>
              <tr>
                <th>Rubric Key</th>
                <th>Version</th>
                <th>Name</th>
                <th>Min Pass Score</th>
                <th>SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {rubrics.map((r) => (
                <tr key={r.id}>
                  <td><code>{r.rubric_key}</code></td>
                  <td>v{r.version_number}</td>
                  <td>{r.name}</td>
                  <td>{r.min_pass_score} / 4</td>
                  <td><code>{r.sha256.slice(0, 12)}…</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2>Judge calibration (simulated fixture judge)</h2>
        <p className="muted" role="note">
          Labels are honestly marked <code>synthetic_unreviewed</code>. Offline fixture judge results are
          simulated contract checks and do not represent live LLM calibration.
        </p>
        <form className="inline-form" onSubmit={handleRunCalibration}>
          <div className="field">
            <label htmlFor="cal-rubric">Rubric version</label>
            <select id="cal-rubric" value={calRubricId} onChange={(e) => setCalRubricId(e.target.value)} required>
              <option value="">Select rubric...</option>
              {rubrics.map((r) => (
                <option key={r.id} value={r.id}>{r.name} (v{r.version_number})</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="cal-ds">Dataset</label>
            <select id="cal-ds" value={calDataset} onChange={(e) => setCalDataset(e.target.value as typeof calDataset)}>
              <option value="CALIBRATION_DEV">CALIBRATION_DEV (20 examples)</option>
              <option value="HELD_OUT">HELD_OUT (30 examples)</option>
            </select>
          </div>
          <button type="submit" className="btn btn-primary" disabled={!calRubricId}>
            Run simulated calibration
          </button>
        </form>

        {calibrations.length > 0 && (
          <table className="members-table" style={{ marginTop: "1rem" }}>
            <thead>
              <tr>
                <th>Dataset</th>
                <th>Judge Mode</th>
                <th>Provenance</th>
                <th>Examples</th>
                <th>Agreement</th>
                <th>False Pass</th>
                <th>Crit False Passes</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {calibrations.map((c) => (
                <tr key={c.id}>
                  <td><code>{c.dataset_label}</code></td>
                  <td><span className="badge">{c.judge_mode}</span></td>
                  <td><span className="badge">{c.label_provenance}</span></td>
                  <td>{c.total_examples}</td>
                  <td>{pct(c.metrics_json.raw_agreement_rate)}</td>
                  <td>{pct(c.metrics_json.false_pass_rate)}</td>
                  <td>
                    <span className={`badge ${c.metrics_json.critical_false_passes > 0 ? "badge-archived" : "badge-owner"}`}>
                      {c.metrics_json.critical_false_passes}
                    </span>
                  </td>
                  <td>
                    <button type="button" className="btn btn-secondary" onClick={() => setSelectedCal(c)}>
                      Confusion matrix
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {selectedCal && (
        <section className="card">
          <h2>Confusion matrix — <code>{selectedCal.dataset_label}</code> ({selectedCal.judge_mode})</h2>
          <table className="members-table">
            <thead>
              <tr>
                <th>Reference \ Predicted</th>
                {labels.map((p) => <th key={p}>{p}</th>)}
              </tr>
            </thead>
            <tbody>
              {labels.map((ref) => (
                <tr key={ref}>
                  <td><strong>{ref}</strong></td>
                  {labels.map((pred) => (
                    <td key={pred}>{selectedCal.confusion_matrix_json?.[ref]?.[pred] ?? 0}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
