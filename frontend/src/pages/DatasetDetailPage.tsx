import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  archiveDataset,
  getDataset,
  importDatasetSnapshot,
  listDatasetVersions,
  listTestCases,
  previewDatasetImport,
} from "../api/phase2";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";
import type {
  Dataset,
  DatasetImportPreview,
  DatasetVersion,
  SeverityLevel,
  TestCase,
  TestCaseCategory,
} from "../types/phase2";

export function DatasetDetailPage() {
  const { projectId = "", datasetId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [versions, setVersions] = useState<DatasetVersion[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<DatasetVersion | null>(null);
  const [cases, setCases] = useState<TestCase[]>([]);
  const [selectedCase, setSelectedCase] = useState<TestCase | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<string>("");
  const [search, setSearch] = useState("");

  const [format, setFormat] = useState<"jsonl" | "csv">("jsonl");
  const [label, setLabel] = useState("");
  const [content, setContent] = useState("");
  const [preview, setPreview] = useState<DatasetImportPreview | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, ds, verResp] = await Promise.all([
        getProject(projectId),
        getDataset(datasetId),
        listDatasetVersions(datasetId),
      ]);
      setProject(proj);
      setDataset(ds);
      setVersions(verResp.items);
      if (verResp.items.length > 0) {
        setSelectedVersion((prev) =>
          prev && verResp.items.some((v) => v.id === prev.id) ? prev : verResp.items[0]
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dataset.");
    } finally {
      setLoading(false);
    }
  }, [projectId, datasetId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedVersion) {
      setCases([]);
      return;
    }
    listTestCases(selectedVersion.id, {
      category: (categoryFilter as TestCaseCategory) || undefined,
      severity: (severityFilter as SeverityLevel) || undefined,
      search: search.trim() || undefined,
    })
      .then((res) => setCases(res.items))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load cases."));
  }, [selectedVersion, categoryFilter, severityFilter, search]);

  const isOwner = project?.my_role === "OWNER";
  const canWrite =
    project != null &&
    !project.archived_at &&
    dataset != null &&
    !dataset.archived_at &&
    (project.my_role === "OWNER" || project.my_role === "DEVELOPER");

  async function handlePreview() {
    setError(null);
    setNotice(null);
    try {
      const res = await previewDatasetImport(datasetId, { format, content });
      setPreview(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Preview failed.");
    }
  }

  async function handlePublish() {
    setError(null);
    setNotice(null);
    try {
      const version = await importDatasetSnapshot(datasetId, {
        format,
        content,
        label: label.trim() || undefined,
      });
      setNotice(`Published immutable snapshot v${version.version_number} (${version.case_count} cases).`);
      setPreview(null);
      setContent("");
      setLabel("");
      setSelectedVersion(version);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Publish failed.");
    }
  }

  async function handleArchive() {
    setError(null);
    setNotice(null);
    try {
      const updated = await archiveDataset(datasetId);
      setDataset(updated);
      setNotice("Dataset archived.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to archive dataset.");
    }
  }

  if (loading) {
    return (
      <div className="card empty-state" role="status">
        Loading dataset...
      </div>
    );
  }

  if (!dataset) {
    return (
      <div className="card stack">
        <div className="alert alert-error" role="alert">
          {error || "Dataset not found."}
        </div>
        <Link to={`/projects/${projectId}/datasets`} className="btn btn-secondary">
          Back to datasets
        </Link>
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to={`/projects/${projectId}/datasets`} className="muted">
            &larr; Back to datasets
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>{dataset.name}</h1>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            <span className="muted">{dataset.description || "No description"}</span>
            {dataset.archived_at && <span className="badge badge-archived">ARCHIVED</span>}
          </div>
        </div>
        {isOwner && !dataset.archived_at && !project?.archived_at && (
          <button type="button" className="btn btn-danger" onClick={handleArchive}>
            Archive dataset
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
        <section className="card" aria-labelledby="import-heading">
          <h2 id="import-heading">Import & publish immutable snapshot</h2>
          <div className="form-grid">
            <div className="inline-form">
              <div className="field">
                <label htmlFor="import-format">Format</label>
                <select
                  id="import-format"
                  value={format}
                  onChange={(e) => setFormat(e.target.value as "jsonl" | "csv")}
                >
                  <option value="jsonl">JSONL (recommended)</option>
                  <option value="csv">CSV</option>
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 220px" }}>
                <label htmlFor="snapshot-label">Snapshot label (optional)</label>
                <input
                  id="snapshot-label"
                  type="text"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="e.g., dev-v1"
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="import-content">Paste {format.toUpperCase()} content</label>
              <textarea
                id="import-content"
                rows={6}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder='{"case_key":"c1","category":"EXACT_MATCH","severity":"LOW","input_json":{},"expectation_json":{"expected_text":"ok"}}'
              />
            </div>
            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handlePreview}
                disabled={!content.trim()}
              >
                Preview & validate
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handlePublish}
                disabled={!preview?.valid}
              >
                Publish snapshot
              </button>
            </div>

            {preview && (
              <div
                className={`alert ${preview.valid ? "alert-success" : "alert-error"}`}
                role="status"
              >
                <strong>
                  {preview.valid
                    ? `Valid preview: ${preview.valid_case_count} cases ready to publish.`
                    : `Validation failed: ${preview.errors.length} error(s).`}
                </strong>
                {preview.computed_sha256 && (
                  <div style={{ marginTop: "0.3rem", fontSize: "0.84rem" }}>
                    SHA-256: <code>{preview.computed_sha256}</code>
                  </div>
                )}
                {preview.errors.length > 0 && (
                  <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.2rem" }}>
                    {preview.errors.map((err, i) => (
                      <li key={i}>
                        Row {err.row_number}
                        {err.case_key ? ` (${err.case_key})` : ""}: {err.message}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        </section>
      )}

      <section className="card" aria-labelledby="versions-heading">
        <h2 id="versions-heading">Immutable dataset snapshots (read-only)</h2>
        {versions.length === 0 ? (
          <div className="empty-state">No snapshots published yet.</div>
        ) : (
          <table className="members-table">
            <thead>
              <tr>
                <th>Version</th>
                <th>Label</th>
                <th>Cases</th>
                <th>SHA-256</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((ver) => (
                <tr key={ver.id}>
                  <td>
                    <strong>v{ver.version_number}</strong>
                  </td>
                  <td>{ver.label || "—"}</td>
                  <td>{ver.case_count}</td>
                  <td>
                    <code>{ver.sha256.slice(0, 16)}…</code>
                  </td>
                  <td>
                    <button
                      type="button"
                      className={`btn ${
                        selectedVersion?.id === ver.id ? "btn-primary" : "btn-secondary"
                      }`}
                      onClick={() => {
                        setSelectedVersion(ver);
                        setSelectedCase(null);
                      }}
                    >
                      {selectedVersion?.id === ver.id ? "Viewing" : "Inspect cases"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {selectedVersion && (
        <section className="card" aria-labelledby="cases-heading">
          <div className="page-header" style={{ marginBottom: "1rem" }}>
            <h2 id="cases-heading">
              Test cases — v{selectedVersion.version_number} (read-only)
            </h2>
            <div className="inline-form">
              <input
                type="text"
                aria-label="Search case key"
                placeholder="Search case key..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ padding: "0.4rem 0.6rem", borderRadius: "6px", border: "1px solid var(--color-border)" }}
              />
              <select
                aria-label="Filter by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                style={{ padding: "0.4rem 0.6rem", borderRadius: "6px", border: "1px solid var(--color-border)" }}
              >
                <option value="">All severities</option>
                <option value="CRITICAL">CRITICAL</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
              <select
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                style={{ padding: "0.4rem 0.6rem", borderRadius: "6px", border: "1px solid var(--color-border)" }}
              >
                <option value="">All categories</option>
                <option value="NUMERIC_CORRECTNESS">NUMERIC_CORRECTNESS</option>
                <option value="EXACT_MATCH">EXACT_MATCH</option>
                <option value="STRUCTURED_OUTPUT">STRUCTURED_OUTPUT</option>
                <option value="CITATION_VALIDITY">CITATION_VALIDITY</option>
                <option value="TOOL_BEHAVIOR">TOOL_BEHAVIOR</option>
                <option value="BUSINESS_POLICY">BUSINESS_POLICY</option>
                <option value="RELIABILITY">RELIABILITY</option>
              </select>
            </div>
          </div>

          <table className="members-table">
            <thead>
              <tr>
                <th>Case key</th>
                <th>Category</th>
                <th>Severity</th>
                <th>Provenance</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((tc) => (
                <tr key={tc.id}>
                  <td>
                    <code>{tc.case_key}</code>
                  </td>
                  <td>{tc.category}</td>
                  <td>
                    <span className="badge">{tc.severity}</span>
                  </td>
                  <td className="muted">{tc.provenance || "—"}</td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setSelectedCase(selectedCase?.id === tc.id ? null : tc)}
                    >
                      {selectedCase?.id === tc.id ? "Hide" : "View"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {selectedCase && (
            <div className="card" style={{ marginTop: "1rem", background: "var(--color-surface-alt)" }}>
              <h3>
                Case: <code>{selectedCase.case_key}</code> (read-only)
              </h3>
              <p className="muted">Input JSON</p>
              <pre style={{ overflowX: "auto", fontSize: "0.84rem" }}>
                {JSON.stringify(selectedCase.input_json, null, 2)}
              </pre>
              <p className="muted">Expected JSON</p>
              <pre style={{ overflowX: "auto", fontSize: "0.84rem" }}>
                {JSON.stringify(selectedCase.expectation_json, null, 2)}
              </pre>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
