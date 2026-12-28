import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { archiveTarget, createTargetVersion, getTarget, listTargetVersions } from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import { EXECUTION_STATUS_LABELS, type Target, type TargetVersion } from "../types/phase2";

export function TargetDetailPage() {
  const { projectId = "", targetId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [target, setTarget] = useState<Target | null>(null);
  const [versions, setVersions] = useState<TargetVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [versionLabel, setVersionLabel] = useState("");
  const [modelId, setModelId] = useState("");
  const [configText, setConfigText] = useState("{}");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, tgt, verResp] = await Promise.all([
        getProject(projectId),
        getTarget(targetId),
        listTargetVersions(targetId),
      ]);
      setProject(proj);
      setTarget(tgt);
      setVersions(verResp.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load target details.");
    } finally {
      setLoading(false);
    }
  }, [projectId, targetId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const isOwner = project?.my_role === "OWNER";
  const canWrite =
    project != null &&
    !project.archived_at &&
    target != null &&
    !target.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  async function handleCreateVersion(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(configText) as Record<string, unknown>;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Config must be a JSON object.");
      }
    } catch {
      setError("Configuration JSON must be a valid JSON object.");
      return;
    }

    try {
      await createTargetVersion(targetId, {
        version_label: versionLabel.trim(),
        model_id: modelId.trim() || undefined,
        config_json: parsed,
      });
      setVersionLabel("");
      setModelId("");
      setConfigText("{}");
      setNotice("Immutable target version registered.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to register version.");
    }
  }

  async function handleArchive() {
    setError(null);
    setNotice(null);
    try {
      const updated = await archiveTarget(targetId);
      setTarget(updated);
      setNotice("Target archived.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to archive target.");
    }
  }

  if (loading) {
    return (
      <div className="card empty-state" role="status">
        Loading target...
      </div>
    );
  }

  if (!target) {
    return (
      <div className="card stack">
        <div className="alert alert-error" role="alert">
          {error || "Target not found."}
        </div>
        <Link to={`/projects/${projectId}/targets`} className="btn btn-secondary">
          Back to targets
        </Link>
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to={`/projects/${projectId}/targets`} className="muted">
            &larr; Back to targets
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>{target.name}</h1>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
            <span className="badge badge-owner">{target.target_type}</span>
            <span className="badge">{target.adapter_key}</span>
            {target.archived_at && <span className="badge badge-archived">ARCHIVED</span>}
          </div>
          <p className="muted" style={{ marginTop: "0.3rem" }}>
            {EXECUTION_STATUS_LABELS[target.execution_status] ?? target.execution_status}
          </p>
        </div>
        {isOwner && !target.archived_at && !project?.archived_at && (
          <button type="button" className="btn btn-danger" onClick={handleArchive}>
            Archive target
          </button>
        )}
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

      {canWrite && (
        <section className="card" aria-labelledby="new-version-heading">
          <h2 id="new-version-heading">Register immutable version</h2>
          <form className="form-grid" onSubmit={handleCreateVersion}>
            <div className="inline-form">
              <div className="field" style={{ flex: "1 1 180px" }}>
                <label htmlFor="ver-label">Version label</label>
                <input
                  id="ver-label"
                  type="text"
                  value={versionLabel}
                  onChange={(e) => setVersionLabel(e.target.value)}
                  placeholder="e.g., baseline-v1"
                  required
                />
              </div>
              <div className="field" style={{ flex: "1 1 180px" }}>
                <label htmlFor="ver-model">Model ID (optional metadata)</label>
                <input
                  id="ver-model"
                  type="text"
                  value={modelId}
                  onChange={(e) => setModelId(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="ver-config">Configuration JSON (no credentials or URLs)</label>
              <textarea
                id="ver-config"
                rows={3}
                value={configText}
                onChange={(e) => setConfigText(e.target.value)}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                Register version
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="versions-list-heading">
        <h2 id="versions-list-heading">Immutable versions (read-only)</h2>
        {versions.length === 0 ? (
          <div className="empty-state">No versions registered yet.</div>
        ) : (
          <table className="members-table">
            <thead>
              <tr>
                <th>Label</th>
                <th>Model ID</th>
                <th>Config SHA-256</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((ver) => (
                <tr key={ver.id}>
                  <td>
                    <strong>{ver.version_label}</strong>
                  </td>
                  <td>{ver.model_id || "—"}</td>
                  <td>
                    <code>{ver.config_hash.slice(0, 16)}…</code>
                  </td>
                  <td>{new Date(ver.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
