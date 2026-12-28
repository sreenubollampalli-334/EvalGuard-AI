import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { createTarget, listTargets } from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import {
  ADAPTER_KEYS_BY_TYPE,
  EXECUTION_STATUS_LABELS,
  type Target,
  type TargetType,
} from "../types/phase2";

export function TargetsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [targets, setTargets] = useState<Target[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [targetType, setTargetType] = useState<TargetType>("FIXTURE");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, resp] = await Promise.all([
        getProject(projectId),
        listTargets(projectId, includeArchived),
      ]);
      setProject(proj);
      setTargets(resp.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load targets.");
    } finally {
      setLoading(false);
    }
  }, [projectId, includeArchived]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canWrite =
    project != null &&
    !project.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);
    if (name.trim().length < 2) {
      setFormError("Target name must be at least 2 characters long.");
      return;
    }
    setSubmitting(true);
    try {
      await createTarget(projectId, {
        name: name.trim(),
        description: description.trim() || undefined,
        target_type: targetType,
        adapter_key: ADAPTER_KEYS_BY_TYPE[targetType],
        allowed_config_json: { mode: "metadata_only" },
      });
      setName("");
      setDescription("");
      await loadData();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Unable to register target.");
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
          <h1 style={{ marginTop: "0.35rem" }}>{project ? `${project.name} — Targets` : "Targets"}</h1>
          <p className="muted">Register target application metadata. No live execution in Phase 2.</p>
        </div>
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(e) => setIncludeArchived(e.target.checked)}
          />
          Show archived
        </label>
      </div>

      <ProjectNav projectId={projectId} />

      {canWrite && (
        <section className="card" aria-labelledby="register-target-heading">
          <h2 id="register-target-heading">Register target</h2>
          {formError && (
            <div className="alert alert-error" role="alert">
              {formError}
            </div>
          )}
          <form className="inline-form" onSubmit={handleCreate}>
            <div className="field" style={{ flex: "1 1 200px" }}>
              <label htmlFor="target-name">Target name</label>
              <input
                id="target-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ flex: "1 1 160px" }}>
              <label htmlFor="target-type">Target type</label>
              <select
                id="target-type"
                value={targetType}
                onChange={(e) => setTargetType(e.target.value as TargetType)}
              >
                <option value="FIXTURE">FIXTURE</option>
                <option value="MODEL_API">MODEL_API</option>
                <option value="FINSIGHT">FINSIGHT</option>
                <option value="MOCK_AGENT">MOCK_AGENT</option>
              </select>
            </div>
            <div className="field" style={{ flex: "2 1 220px" }}>
              <label htmlFor="target-desc">Description</label>
              <input
                id="target-desc"
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional description"
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Registering..." : "Register target"}
            </button>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="targets-list-heading">
        <h2 id="targets-list-heading">Registered targets</h2>
        {loading && (
          <div className="empty-state" role="status">
            Loading targets...
          </div>
        )}
        {!loading && error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}
        {!loading && !error && targets.length === 0 && (
          <div className="empty-state">No targets registered yet.</div>
        )}
        {!loading && !error && targets.length > 0 && (
          <div className="projects-list">
            {targets.map((target) => (
              <article key={target.id} className="card project-row">
                <div>
                  <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                    <Link
                      to={`/projects/${projectId}/targets/${target.id}`}
                      style={{ fontWeight: 700 }}
                    >
                      {target.name}
                    </Link>
                    <span className="badge badge-owner">{target.target_type}</span>
                    {target.archived_at && <span className="badge badge-archived">ARCHIVED</span>}
                  </div>
                  <p className="muted" style={{ marginTop: "0.2rem" }}>
                    {EXECUTION_STATUS_LABELS[target.execution_status] ?? target.execution_status}
                  </p>
                </div>
                <Link to={`/projects/${projectId}/targets/${target.id}`} className="btn btn-secondary">
                  Details & Versions
                </Link>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
