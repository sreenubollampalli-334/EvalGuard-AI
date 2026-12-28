import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api/client";
import { createProject, listProjects } from "../api/projects";
import type { Project } from "../types/api";

export function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listProjects(includeArchived);
      setProjects(response.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    if (name.trim().length < 2) {
      setFormError("Project name must be at least 2 characters long.");
      return;
    }

    setCreating(true);
    try {
      await createProject({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      setName("");
      setDescription("");
      await loadProjects();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Unable to create project.");
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1>Projects</h1>
          <p className="muted">Manage workspaces and project membership.</p>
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

      <section className="card" aria-labelledby="new-project-heading">
        <h2 id="new-project-heading">Create project</h2>
        {formError && (
          <div className="alert alert-error" role="alert">
            {formError}
          </div>
        )}
        <form className="inline-form" onSubmit={handleCreate}>
          <div className="field" style={{ flex: "1 1 220px" }}>
            <label htmlFor="project-name">Project name</label>
            <input
              id="project-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., FinSight Reliability"
              required
            />
          </div>
          <div className="field" style={{ flex: "2 1 280px" }}>
            <label htmlFor="project-description">Description</label>
            <input
              id="project-description"
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional summary"
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={creating}>
            {creating ? "Creating..." : "Create project"}
          </button>
        </form>
      </section>

      <section className="card" aria-labelledby="projects-list-heading">
        <h2 id="projects-list-heading">Your projects</h2>

        {loading && (
          <div className="empty-state" role="status" aria-live="polite">
            Loading projects...
          </div>
        )}

        {!loading && error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {!loading && !error && projects.length === 0 && (
          <div className="empty-state">
            No projects yet. Create your first project above to get started.
          </div>
        )}

        {!loading && !error && projects.length > 0 && (
          <div className="projects-list">
            {projects.map((project) => (
              <article key={project.id} className="card project-row">
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <Link
                      to={`/projects/${project.id}`}
                      style={{ fontWeight: 700, fontSize: "1.02rem" }}
                    >
                      {project.name}
                    </Link>
                    <span
                      className={`badge ${project.my_role === "OWNER" ? "badge-owner" : ""}`}
                    >
                      {project.my_role}
                    </span>
                    {project.archived_at && (
                      <span className="badge badge-archived">ARCHIVED</span>
                    )}
                  </div>
                  <p className="muted" style={{ marginTop: "0.2rem" }}>
                    {project.description || "No description provided."}
                  </p>
                </div>
                <Link to={`/projects/${project.id}`} className="btn btn-secondary">
                  Open
                </Link>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
