import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  addProjectMember,
  archiveProject,
  getProject,
  listProjectMembers,
  removeProjectMember,
  updateProject,
  updateProjectMemberRole,
} from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project, ProjectMember, ProjectRole } from "../types/api";

export function ProjectDetailPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<ProjectRole>("DEVELOPER");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, memResp] = await Promise.all([
        getProject(projectId),
        listProjectMembers(projectId),
      ]);
      setProject(proj);
      setMembers(memResp.items);
      setEditName(proj.name);
      setEditDescription(proj.description ?? "");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load project details.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const isOwner = project?.my_role === "OWNER";
  const isArchived = Boolean(project?.archived_at);
  const canEdit = isOwner && !isArchived;

  async function handleSaveProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const updated = await updateProject(projectId, {
        name: editName.trim(),
        description: editDescription.trim() || null,
      });
      setProject(updated);
      setNotice("Project updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to update project.");
    }
  }

  async function handleArchive() {
    setError(null);
    setNotice(null);
    try {
      const archived = await archiveProject(projectId);
      setProject(archived);
      setNotice("Project archived.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to archive project.");
    }
  }

  async function handleAddMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await addProjectMember(projectId, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setMemberEmail("");
      setNotice("Member added.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to add member.");
    }
  }

  async function handleRoleChange(userId: string, role: ProjectRole) {
    setError(null);
    setNotice(null);
    try {
      await updateProjectMemberRole(projectId, userId, role);
      setNotice("Member role updated.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to update member role.");
    }
  }

  async function handleRemove(userId: string) {
    setError(null);
    setNotice(null);
    try {
      await removeProjectMember(projectId, userId);
      setNotice("Member removed.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to remove member.");
    }
  }

  if (loading) {
    return (
      <div className="card empty-state" role="status" aria-live="polite">
        Loading project...
      </div>
    );
  }

  if (!project) {
    return (
      <div className="card stack">
        <div className="alert alert-error" role="alert">
          {error || "Project not found."}
        </div>
        <Link to="/projects" className="btn btn-secondary">
          Back to projects
        </Link>
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">
            &larr; Back to projects
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>{project.name}</h1>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            <span className="muted">Slug: {project.slug}</span>
            <span className={`badge ${isOwner ? "badge-owner" : ""}`}>{project.my_role}</span>
            {isArchived && <span className="badge badge-archived">ARCHIVED</span>}
          </div>
        </div>
        {canEdit && (
          <button type="button" className="btn btn-danger" onClick={handleArchive}>
            Archive project
          </button>
        )}
      </div>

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

      <ProjectNav projectId={projectId} />

      {canEdit && (
        <section className="card" aria-labelledby="project-settings-heading">
          <h2 id="project-settings-heading">Project details</h2>
          <form className="form-grid" onSubmit={handleSaveProject}>
            <div className="field">
              <label htmlFor="edit-project-name">Name</label>
              <input
                id="edit-project-name"
                type="text"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="edit-project-description">Description</label>
              <textarea
                id="edit-project-description"
                rows={2}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                Save changes
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="members-heading">
        <h2 id="members-heading">Members</h2>

        {canEdit && (
          <form
            className="inline-form"
            onSubmit={handleAddMember}
            style={{ marginBottom: "1.25rem" }}
          >
            <div className="field" style={{ flex: "2 1 220px" }}>
              <label htmlFor="member-email">Registered user email</label>
              <input
                id="member-email"
                type="email"
                value={memberEmail}
                onChange={(e) => setMemberEmail(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ flex: "1 1 140px" }}>
              <label htmlFor="member-role">Role</label>
              <select
                id="member-role"
                value={memberRole}
                onChange={(e) => setMemberRole(e.target.value as ProjectRole)}
              >
                <option value="DEVELOPER">DEVELOPER</option>
                <option value="REVIEWER">REVIEWER</option>
                <option value="OWNER">OWNER</option>
              </select>
            </div>
            <button type="submit" className="btn btn-primary">
              Add member
            </button>
          </form>
        )}

        <table className="members-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              {canEdit && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {members.map((member) => (
              <tr key={member.id}>
                <td>{member.display_name}</td>
                <td>{member.email}</td>
                <td>
                  {canEdit ? (
                    <select
                      aria-label={`Role for ${member.email}`}
                      value={member.role}
                      onChange={(e) =>
                        void handleRoleChange(member.user_id, e.target.value as ProjectRole)
                      }
                    >
                      <option value="OWNER">OWNER</option>
                      <option value="DEVELOPER">DEVELOPER</option>
                      <option value="REVIEWER">REVIEWER</option>
                    </select>
                  ) : (
                    <span className="badge">{member.role}</span>
                  )}
                </td>
                {canEdit && (
                  <td>
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => void handleRemove(member.user_id)}
                    >
                      Remove
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
