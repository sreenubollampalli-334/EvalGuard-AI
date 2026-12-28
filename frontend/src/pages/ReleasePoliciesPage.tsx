import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { createReleasePolicy, listReleasePolicies } from "../api/phase5";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { ReleasePolicy } from "../types/phase5";

export function ReleasePoliciesPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [policies, setPolicies] = useState<ReleasePolicy[]>([]);
  const [name, setName] = useState("");
  const [minCov, setMinCov] = useState("1.0");
  const [minPass, setMinPass] = useState("0.9");
  const [maxReg, setMaxReg] = useState("0");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [proj, resp] = await Promise.all([
        getProject(projectId),
        listReleasePolicies(projectId),
      ]);
      setProject(proj);
      setPolicies(resp.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load policies.");
    }
  }, [projectId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const isOwner = project?.my_role === "OWNER";

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await createReleasePolicy(projectId, {
        name: name.trim(),
        min_evaluation_coverage: Number(minCov),
        min_decided_pass_rate: Number(minPass),
        max_regressions: Number(maxReg),
      });
      setName("");
      setNotice("Immutable release policy version registered.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to create policy.");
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
            {project ? `${project.name} — Release Policies` : "Release Policies"}
          </h1>
          <p className="muted">
            Immutable declarative gate thresholds. Critical safety gates cannot be disabled.
          </p>
        </div>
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

      {isOwner && (
        <section className="card" aria-labelledby="new-policy-heading">
          <h2 id="new-policy-heading">Register release policy version</h2>
          <form className="inline-form" onSubmit={handleCreate}>
            <div className="field" style={{ flex: "2 1 200px" }}>
              <label htmlFor="pol-name">Policy name</label>
              <input
                id="pol-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ flex: "1 1 110px" }}>
              <label htmlFor="pol-cov">Min coverage</label>
              <input
                id="pol-cov"
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={minCov}
                onChange={(e) => setMinCov(e.target.value)}
              />
            </div>
            <div className="field" style={{ flex: "1 1 110px" }}>
              <label htmlFor="pol-pass">Min pass rate</label>
              <input
                id="pol-pass"
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={minPass}
                onChange={(e) => setMinPass(e.target.value)}
              />
            </div>
            <div className="field" style={{ flex: "1 1 110px" }}>
              <label htmlFor="pol-reg">Max regressions</label>
              <input
                id="pol-reg"
                type="number"
                min="0"
                value={maxReg}
                onChange={(e) => setMaxReg(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              Register policy
            </button>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="pol-list-heading">
        <h2 id="pol-list-heading">Immutable policies (read-only)</h2>
        {policies.length === 0 ? (
          <div className="empty-state">No release policies registered yet.</div>
        ) : (
          <table className="members-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Version</th>
                <th>Min Coverage</th>
                <th>Min Pass Rate</th>
                <th>Max Regressions</th>
              </tr>
            </thead>
            <tbody>
              {policies.map((p) => (
                <tr key={p.id}>
                  <td>
                    <strong>{p.name}</strong>
                  </td>
                  <td>v{p.version_number}</td>
                  <td>{(p.min_evaluation_coverage * 100).toFixed(0)}%</td>
                  <td>{(p.min_decided_pass_rate * 100).toFixed(0)}%</td>
                  <td>{p.max_regressions}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
