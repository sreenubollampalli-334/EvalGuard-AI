import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  cancelMutationCampaign,
  createMutationCampaign,
  createMutationSpec,
  getMutationCampaignResults,
  listMutationCampaigns,
  listMutationSpecs,
  type MutationCampaign,
  type MutationResultItem,
  type MutationSpec,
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
import type { DatasetVersion, EvaluatorConfig, Target, TargetVersion } from "../types/phase2";

const MUTATION_CATEGORIES = [
  "INCORRECT_NUMERIC",
  "INCORRECT_UNIT",
  "INCORRECT_PERIOD",
  "REMOVED_CITATION",
  "INCORRECT_TOOL_ARGS",
  "MISSING_APPROVAL",
  "INVALID_OWNERSHIP",
  "INCORRECT_REFUND_AMOUNT",
  "DUPLICATE_MOCK_ACTION",
  "INCORRECT_EVENT_ORDER",
  "INVALID_STRUCTURED_OUTPUT",
  "MISSING_REQUIRED_EVIDENCE",
] as const;

export function MutationsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [targets, setTargets] = useState<Target[]>([]);
  const [targetVersions, setTargetVersions] = useState<Array<{ id: string; label: string }>>([]);
  const [datasetVersions, setDatasetVersions] = useState<Array<{ id: string; label: string }>>([]);
  const [evaluatorConfigs, setEvaluatorConfigs] = useState<EvaluatorConfig[]>([]);
  const [specs, setSpecs] = useState<MutationSpec[]>([]);
  const [campaigns, setCampaigns] = useState<MutationCampaign[]>([]);
  const [selectedCampaign, setSelectedCampaign] = useState<MutationCampaign | null>(null);
  const [results, setResults] = useState<MutationResultItem[]>([]);

  const [targetId, setTargetId] = useState("");
  const [mutKey, setMutKey] = useState("");
  const [mutName, setMutName] = useState("");
  const [mutCat, setMutCat] = useState<string>("MISSING_APPROVAL");
  const [mutSev, setMutSev] = useState("CRITICAL");
  const [variantKey, setVariantKey] = useState("refund_missing_approval_guard_v2");
  const [isControl, setIsControl] = useState(false);

  const [campTvId, setCampTvId] = useState("");
  const [campDvId, setCampDvId] = useState("");
  const [campEcId, setCampEcId] = useState("");
  const [campMode, setCampMode] = useState<"OFFLINE_FIXTURE" | "FINSIGHT_REPLAY" | "MOCK_AGENT_SANDBOX">(
    "MOCK_AGENT_SANDBOX"
  );
  const [selectedSpecIds, setSelectedSpecIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [proj, tgtResp, dsResp, ecResp, spResp, cmpResp] = await Promise.all([
        getProject(projectId),
        listTargets(projectId, false),
        listDatasets(projectId, false),
        listEvaluatorConfigs(projectId),
        listMutationSpecs(projectId),
        listMutationCampaigns(projectId),
      ]);
      setProject(proj);
      setTargets(tgtResp.items);
      setEvaluatorConfigs(ecResp.items);
      setSpecs(spResp.items);
      setCampaigns(cmpResp.items);
      if (tgtResp.items.length > 0 && !targetId) setTargetId(tgtResp.items[0].id);

      const tvs: Array<{ id: string; label: string }> = [];
      for (const t of tgtResp.items) {
        const vr = await listTargetVersions(t.id);
        for (const v of vr.items as TargetVersion[]) {
          tvs.push({ id: v.id, label: `[${t.target_type}] ${t.name} — ${v.version_label}` });
        }
      }
      setTargetVersions(tvs);
      if (tvs.length > 0 && !campTvId) setCampTvId(tvs[0].id);

      const dvs: Array<{ id: string; label: string }> = [];
      for (const d of dsResp.items) {
        const vr = await listDatasetVersions(d.id);
        for (const v of vr.items as DatasetVersion[]) {
          dvs.push({ id: v.id, label: `${d.name} — v${v.version_number} (${v.case_count})` });
        }
      }
      setDatasetVersions(dvs);
      if (dvs.length > 0 && !campDvId) setCampDvId(dvs[0].id);
      if (ecResp.items.length > 0 && !campEcId) setCampEcId(ecResp.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load mutation testing data.");
    }
  }, [projectId, targetId, campTvId, campDvId, campEcId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreateSpec(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      await createMutationSpec(projectId, {
        target_id: targetId,
        mutation_key: mutKey,
        name: mutName,
        mutation_category: mutCat,
        severity: mutSev,
        applicable_case_keys: [],
        controlled_variant_key: variantKey,
        is_control: isControl,
      });
      setMutKey("");
      setMutName("");
      setIsControl(false);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create mutation spec.");
    }
  }

  async function handleCreateCampaign(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      const created = await createMutationCampaign(projectId, {
        baseline_target_version_id: campTvId,
        dataset_version_id: campDvId,
        evaluator_config_id: campEcId,
        mode: campMode,
        mutation_spec_ids: selectedSpecIds,
        baseline_variant_key: campMode === "MOCK_AGENT_SANDBOX" ? "refund_baseline_v1" : undefined,
      });
      await loadData();
      await inspectCampaign(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start mutation campaign.");
    }
  }

  async function inspectCampaign(c: MutationCampaign) {
    setSelectedCampaign(c);
    const r = await getMutationCampaignResults(c.id);
    setResults(r);
  }

  function toggleSpec(id: string) {
    setSelectedSpecIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            {project ? `${project.name} — Mutation Testing` : "Mutation Testing"}
          </h1>
          <p className="muted">
            Measure whether your deterministic evaluation suite detects controlled application defects.
          </p>
        </div>
        <span className="badge badge-owner">OFFLINE ONLY</span>
      </div>

      <ProjectNav projectId={projectId} />

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      <section className="card">
        <h2>Register mutation specification</h2>
        <form className="inline-form" onSubmit={handleCreateSpec}>
          <div className="field">
            <label htmlFor="mut-target">Target</label>
            <select id="mut-target" value={targetId} onChange={(e) => setTargetId(e.target.value)} required>
              {targets.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="mut-key">Mutation key</label>
            <input id="mut-key" value={mutKey} onChange={(e) => setMutKey(e.target.value)} placeholder="M-MISS-APPR" required />
          </div>
          <div className="field">
            <label htmlFor="mut-name">Name</label>
            <input id="mut-name" value={mutName} onChange={(e) => setMutName(e.target.value)} placeholder="Missing Approval Guard" required />
          </div>
          <div className="field">
            <label htmlFor="mut-cat">Category</label>
            <select id="mut-cat" value={mutCat} onChange={(e) => setMutCat(e.target.value)}>
              {MUTATION_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="mut-sev">Severity</label>
            <select id="mut-sev" value={mutSev} onChange={(e) => setMutSev(e.target.value)}>
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="mut-var">Controlled variant key</label>
            <input id="mut-var" value={variantKey} onChange={(e) => setVariantKey(e.target.value)} required />
          </div>
          <label className="badge" style={{ cursor: "pointer", alignSelf: "flex-end", marginBottom: "0.4rem" }}>
            <input type="checkbox" checked={isControl} onChange={(e) => setIsControl(e.target.checked)} /> Good control
          </label>
          <button type="submit" className="btn btn-primary">Add spec</button>
        </form>
      </section>

      <section className="card">
        <h2>Launch mutation campaign</h2>
        <form className="form-grid" onSubmit={handleCreateCampaign}>
          <div className="inline-form">
            <div className="field">
              <label htmlFor="cmp-tv">Baseline target version</label>
              <select id="cmp-tv" value={campTvId} onChange={(e) => setCampTvId(e.target.value)} required>
                {targetVersions.map((tv) => <option key={tv.id} value={tv.id}>{tv.label}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="cmp-dv">Dataset snapshot</label>
              <select id="cmp-dv" value={campDvId} onChange={(e) => setCampDvId(e.target.value)} required>
                {datasetVersions.map((dv) => <option key={dv.id} value={dv.id}>{dv.label}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="cmp-ec">Evaluator config</label>
              <select id="cmp-ec" value={campEcId} onChange={(e) => setCampEcId(e.target.value)} required>
                {evaluatorConfigs.map((ec) => <option key={ec.id} value={ec.id}>{ec.name} (v{ec.version_number})</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="cmp-mode">Mode</label>
              <select id="cmp-mode" value={campMode} onChange={(e) => setCampMode(e.target.value as typeof campMode)}>
                <option value="MOCK_AGENT_SANDBOX">MOCK_AGENT_SANDBOX</option>
                <option value="FINSIGHT_REPLAY">FINSIGHT_REPLAY</option>
                <option value="OFFLINE_FIXTURE">OFFLINE_FIXTURE</option>
              </select>
            </div>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
            {specs.map((sp) => (
              <label key={sp.id} className="badge" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={selectedSpecIds.includes(sp.id)}
                  onChange={() => toggleSpec(sp.id)}
                />{" "}
                {sp.mutation_key} ({sp.severity})
              </label>
            ))}
          </div>
          <button type="submit" className="btn btn-primary" disabled={selectedSpecIds.length === 0}>
            Start mutation campaign ({selectedSpecIds.length} mutant{selectedSpecIds.length === 1 ? "" : "s"})
          </button>
        </form>
      </section>

      <section className="card">
        <h2>Campaign history</h2>
        {campaigns.length === 0 ? (
          <div className="empty-state">No mutation campaigns yet.</div>
        ) : (
          <table className="members-table">
            <thead>
              <tr>
                <th>Campaign</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Mutation Score (Genuine Only)</th>
                <th>Coverage</th>
                <th>Killed / Survived / Unres</th>
                <th>Good Controls</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {campaigns.map((c) => (
                <tr key={c.id}>
                  <td><code>{c.id.slice(0, 8)}…</code></td>
                  <td><span className="badge badge-owner">{c.mode}</span></td>
                  <td><span className="badge">{c.status}</span></td>
                  <td>{c.metrics.mutation_score_pct !== null ? `${c.metrics.mutation_score_pct.toFixed(1)}%` : "N/A"}</td>
                  <td>{c.metrics.evaluated_coverage_pct !== null ? `${c.metrics.evaluated_coverage_pct.toFixed(1)}%` : "N/A"}</td>
                  <td>{c.metrics.killed} / {c.metrics.survived} / {c.metrics.unresolved}</td>
                  <td>
                    {(c.metrics.controls_total ?? 0) > 0
                      ? `${c.metrics.controls_passed ?? 0}/${c.metrics.controls_total} (${c.metrics.control_acceptance_rate_pct !== null && c.metrics.control_acceptance_rate_pct !== undefined ? `${c.metrics.control_acceptance_rate_pct.toFixed(1)}%` : "N/A"})`
                      : "—"}
                  </td>
                  <td style={{ display: "flex", gap: "0.4rem" }}>
                    <button type="button" className="btn btn-secondary" onClick={() => void inspectCampaign(c)}>
                      Results
                    </button>
                    {(c.status === "QUEUED" || c.status === "RUNNING") && (
                      <button type="button" className="btn btn-secondary" onClick={() => void cancelMutationCampaign(c.id).then(loadData)}>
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

      {selectedCampaign && (
        <section className="card">
          <h2>Campaign <code>{selectedCampaign.id.slice(0, 8)}…</code> mutant results</h2>
          <table className="members-table">
            <thead>
              <tr>
                <th>Mutation Key</th>
                <th>Category</th>
                <th>Severity</th>
                <th>Outcome</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.id}>
                  <td><code>{r.mutation_key}</code>{r.is_control && <span className="badge" style={{ marginLeft: "0.35rem" }}>CONTROL</span>}</td>
                  <td>{r.mutation_category}</td>
                  <td><span className="badge">{r.severity}</span></td>
                  <td>
                    <span
                      className={`badge ${
                        r.outcome === "KILLED" || r.outcome === "CONTROL_PASSED"
                          ? "badge-owner"
                          : r.outcome === "SURVIVED" || r.outcome === "CONTROL_FAILED"
                            ? "badge-archived"
                            : ""
                      }`}
                    >
                      {r.outcome}
                    </span>
                  </td>
                  <td>{r.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
