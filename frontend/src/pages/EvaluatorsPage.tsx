import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { createEvaluatorConfig, listEvaluatorConfigs } from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type { EvaluatorConfig, EvaluatorRuleType, SeverityLevel } from "../types/phase2";

export function EvaluatorsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [configs, setConfigs] = useState<EvaluatorConfig[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [ruleId, setRuleId] = useState("rule-1");
  const [ruleType, setRuleType] = useState<EvaluatorRuleType>("numeric_tolerance");
  const [severity, setSeverity] = useState<SeverityLevel>("HIGH");
  const [paramsText, setParamsText] = useState('{"default_tolerance":"0.01"}');

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, resp] = await Promise.all([
        getProject(projectId),
        listEvaluatorConfigs(projectId),
      ]);
      setProject(proj);
      setConfigs(resp.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load evaluator configs.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canWrite =
    project != null &&
    !project.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  async function handleCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(paramsText) as Record<string, unknown>;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Parameters must be a JSON object.");
      }
    } catch {
      setError("Rule parameters must be a valid JSON object.");
      return;
    }

    try {
      await createEvaluatorConfig(projectId, {
        name: name.trim(),
        rules: [
          {
            rule_id: ruleId.trim(),
            rule_type: ruleType,
            severity_on_fail: severity,
            parameters: parsed,
          },
        ],
      });
      setName("");
      setNotice("Immutable evaluator configuration registered (execution planned in Phase 3).");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to register evaluator config.");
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
            {project ? `${project.name} — Evaluators` : "Evaluators"}
          </h1>
          <p className="muted">
            Register immutable declarative evaluator definitions. Evaluation execution starts in
            Phase 3.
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

      {canWrite && (
        <section className="card" aria-labelledby="new-eval-heading">
          <h2 id="new-eval-heading">Register evaluator configuration</h2>
          <form className="form-grid" onSubmit={handleCreate}>
            <div className="inline-form">
              <div className="field" style={{ flex: "1 1 200px" }}>
                <label htmlFor="eval-name">Config name</label>
                <input
                  id="eval-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div className="field" style={{ flex: "1 1 120px" }}>
                <label htmlFor="eval-rule-id">Rule ID</label>
                <input
                  id="eval-rule-id"
                  type="text"
                  value={ruleId}
                  onChange={(e) => setRuleId(e.target.value)}
                  required
                />
              </div>
              <div className="field" style={{ flex: "1 1 180px" }}>
                <label htmlFor="eval-rule-type">Rule type</label>
                <select
                  id="eval-rule-type"
                  value={ruleType}
                  onChange={(e) => setRuleType(e.target.value as EvaluatorRuleType)}
                >
                  <option value="numeric_tolerance">numeric_tolerance</option>
                  <option value="exact_match">exact_match</option>
                  <option value="json_schema">json_schema</option>
                  <option value="citation_identifiers">citation_identifiers</option>
                  <option value="required_tool">required_tool</option>
                  <option value="event_sequence">event_sequence</option>
                  <option value="duplicate_mock_action">duplicate_mock_action</option>
                  <option value="qualitative_rubric">qualitative_rubric</option>
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 120px" }}>
                <label htmlFor="eval-severity">Severity</label>
                <select
                  id="eval-severity"
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value as SeverityLevel)}
                >
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="HIGH">HIGH</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="LOW">LOW</option>
                </select>
              </div>
            </div>
            <div className="field">
              <label htmlFor="eval-params">Rule parameters JSON</label>
              <textarea
                id="eval-params"
                rows={2}
                value={paramsText}
                onChange={(e) => setParamsText(e.target.value)}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                Register evaluator config
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card" aria-labelledby="eval-list-heading">
        <h2 id="eval-list-heading">Immutable evaluator configurations (read-only)</h2>
        {loading && (
          <div className="empty-state" role="status">
            Loading evaluator configs...
          </div>
        )}
        {!loading && configs.length === 0 && (
          <div className="empty-state">No evaluator configurations registered yet.</div>
        )}
        {!loading && configs.length > 0 && (
          <table className="members-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Version</th>
                <th>Rules</th>
                <th>SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {configs.map((cfg) => (
                <tr key={cfg.id}>
                  <td>
                    <strong>{cfg.name}</strong>
                  </td>
                  <td>v{cfg.version_number}</td>
                  <td>{cfg.config_json.rules.length}</td>
                  <td>
                    <code>{cfg.sha256.slice(0, 16)}…</code>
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
