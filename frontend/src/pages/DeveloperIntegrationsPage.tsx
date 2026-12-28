import { useEffect, useState } from "react";
import { Check, Copy, ExternalLink } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";

function CopyableCode({ label, code }: { label: string; code: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="code-block-wrap">
      <button type="button" className="copy-btn" aria-label={`Copy ${label}`} onClick={() => void handleCopy()}>
        {copied ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
        <span>{copied ? "Copied" : "Copy"}</span>
      </button>
      <pre className="code-block">{code}</pre>
    </div>
  );
}

export function DeveloperIntegrationsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);

  useEffect(() => {
    void getProject(projectId).then(setProject).catch(() => setProject(null));
  }, [projectId]);

  const installSnippet = "pip install -e sdk";
  const sdkSnippet = `from evalguard import EvalGuardClient

with EvalGuardClient("http://127.0.0.1:8000") as client:
    client.login("you@example.com", os.environ["EVALGUARD_PASSWORD"])
    runs = client.list_run_cases("<RUN_ID>")
    print(runs["total"])`;

  const cliSnippet = `export EVALGUARD_BASE_URL="http://127.0.0.1:8000"
export EVALGUARD_EMAIL="you@example.com"
# Set EVALGUARD_PASSWORD in your shell or CI secret store (never pass on CLI flags).
evalguard health --json
evalguard targets list --project-id ${projectId} --json
evalguard evaluate --config evaluation/examples/finsight_replay_eval_config.json --json`;

  const configExample = `{
  "project_id": "${projectId}",
  "baseline_target_version_id": "<BASELINE_TARGET_VERSION_ID>",
  "candidate_target_version_id": "<CANDIDATE_TARGET_VERSION_ID>",
  "dataset_version_id": "<DATASET_VERSION_ID>",
  "evaluator_config_id": "<EVALUATOR_CONFIG_ID>",
  "release_policy_id": "<RELEASE_POLICY_ID>",
  "mode": "OFFLINE_FIXTURE",
  "report_dir": "evaluation/results/ci",
  "report_formats": ["json", "junit", "html"]
}`;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.3rem" }}>
            {project ? `${project.name} — Developer Integrations` : "Developer Integrations"}
          </h1>
          <p className="muted">
            Python SDK, CLI automation, CI release gates, and machine-readable reports. No secrets are displayed here.
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <span className="badge badge-owner">SDK v0.1.0 (local only)</span>
          <a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer" className="btn btn-secondary">
            Swagger UI <ExternalLink size={13} aria-hidden="true" />
          </a>
        </div>
      </div>

      <ProjectNav projectId={projectId} />

      <div className="alert" style={{ background: "var(--color-info-bg)", border: "1px solid var(--color-teal)" }}>
        The Python SDK is <strong>locally installable</strong> (not published to PyPI), and hosted GitHub Actions execution
        has <strong>not yet been verified</strong> on a remote repository.
      </div>

      <section className="card">
        <h2>SDK &amp; CLI Installation</h2>
        <CopyableCode label="install command" code={installSnippet} />
        <p className="muted" style={{ marginTop: "0.6rem" }}>
          Requires Python 3.12+. Communicates exclusively through EvalGuard HTTP APIs with project-level RBAC.
        </p>
      </section>

      <section className="card">
        <h2>Python SDK Example</h2>
        <CopyableCode label="Python SDK example" code={sdkSnippet} />
      </section>

      <section className="card">
        <h2>Authentication &amp; CLI Workflow</h2>
        <CopyableCode label="CLI workflow" code={cliSnippet} />
        <p className="muted" style={{ marginTop: "0.6rem" }}>
          Provide credentials via environment variables (<code>EVALGUARD_ACCESS_TOKEN</code> or{" "}
          <code>EVALGUARD_EMAIL</code>/<code>EVALGUARD_PASSWORD</code>) or <code>--interactive</code> prompt.
        </p>
      </section>

      <section className="card">
        <h2>Declarative Evaluation Config</h2>
        <CopyableCode label="evaluation config" code={configExample} />
      </section>

      <section className="card">
        <h2>CLI Exit Codes &amp; Report Formats</h2>
        <div className="table-scroll">
          <table className="members-table">
            <thead>
              <tr>
                <th>Exit Code</th>
                <th>Meaning</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><code>0</code></td>
                <td>Release gate <code>ELIGIBLE</code> (automated eligibility only; not human sign-off).</td>
              </tr>
              <tr>
                <td><code>1</code></td>
                <td>Release gate <code>NO_GO</code> (regression, critical failure, or unmet mandatory criteria).</td>
              </tr>
              <tr>
                <td><code>2</code></td>
                <td><code>REVIEW_NEEDED</code> or incomplete required evidence.</td>
              </tr>
              <tr>
                <td><code>3</code></td>
                <td>Configuration, authentication, connection, timeout, or execution error.</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ marginTop: "0.75rem" }}>
          Supported machine-readable outputs: JSON (<code>evalguard-report.json</code>), escaped JUnit XML (
          <code>evalguard-junit.xml</code>), and immutable HTML report downloads. GitHub Actions workflow:{" "}
          <code>.github/workflows/evalguard-ci.yml</code>.
        </p>
      </section>
    </div>
  );
}
