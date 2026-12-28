import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { createDataset, listDatasets } from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { Dataset } from "../types/phase2";

export function DatasetsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, resp] = await Promise.all([
        getProject(projectId),
        listDatasets(projectId, includeArchived),
      ]);
      setProject(proj);
      setDatasets(resp.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load datasets.");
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
      setFormError("Dataset name must be at least 2 characters long.");
      return;
    }
    setSubmitting(true);
    try {
      await createDataset(projectId, {
        name: name.trim(),
        description: description.trim() || undefined,
      });
      setName("");
      setDescription("");
      await loadData();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Unable to create dataset.");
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
            {project ? `${project.name} — Datasets` : "Datasets"}
          </h1>
          <p className="muted">Manage versioned evaluation datasets and immutable snapshots.</p>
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
        <section className="card" aria-labelledby="create-dataset-heading">
          <h2 id="create-dataset-heading">Create dataset</h2>
          {formError && (
            <div className="alert alert-error" role="alert">
              {formError}
            </div>
          )}
          <form className="inline-form" onSubmit={handleCreate}>
            <div className="field" style={{ flex: "1 1 220px" }}>
              <label htmlFor="dataset-name">Dataset name</label>
              <input
                id="dataset-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ flex: "2 1 260px" }}>
              <label htmlFor="dataset-desc">Description</label>
              <input
                id="dataset-desc"
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional description"
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Creating..." : "Create dataset"}
            </button>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="datasets-list-heading">
        <h2 id="datasets-list-heading">Datasets</h2>
        {loading && (
          <div className="empty-state" role="status">
            Loading datasets...
          </div>
        )}
        {!loading && error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}
        {!loading && !error && datasets.length === 0 && (
          <div className="empty-state">No datasets yet. Create one above to start importing cases.</div>
        )}
        {!loading && !error && datasets.length > 0 && (
          <div className="projects-list">
            {datasets.map((ds) => (
              <article key={ds.id} className="card project-row">
                <div>
                  <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                    <Link
                      to={`/projects/${projectId}/datasets/${ds.id}`}
                      style={{ fontWeight: 700 }}
                    >
                      {ds.name}
                    </Link>
                    {ds.archived_at && <span className="badge badge-archived">ARCHIVED</span>}
                  </div>
                  <p className="muted" style={{ marginTop: "0.2rem" }}>
                    {ds.description || "No description provided."}
                  </p>
                </div>
                <Link to={`/projects/${projectId}/datasets/${ds.id}`} className="btn btn-secondary">
                  Snapshots & Import
                </Link>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
