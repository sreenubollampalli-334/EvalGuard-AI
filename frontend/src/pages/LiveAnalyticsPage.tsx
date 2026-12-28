import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  createRateCard,
  getLiveStatus,
  getUsageAnalytics,
  listRateCards,
  previewBudget,
  type BudgetPreview,
  type ExecutionCostMode,
  type LiveStatus,
  type RateCard,
  type RateCardVerificationStatus,
  type UsageAnalytics,
} from "../api/phase10";
import { getProject } from "../api/projects";
import { ProjectNav } from "../components/ProjectNav";
import type { Project } from "../types/api";

export function LiveAnalyticsPage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [status, setStatus] = useState<LiveStatus | null>(null);
  const [rateCards, setRateCards] = useState<RateCard[]>([]);
  const [usage, setUsage] = useState<UsageAnalytics | null>(null);
  const [budget, setBudget] = useState<BudgetPreview | null>(null);

  const [provider, setProvider] = useState("groq");
  const [modelId, setModelId] = useState("");
  const [inPrice, setInPrice] = useState("");
  const [outPrice, setOutPrice] = useState("");
  const [source, setSource] = useState("");
  const [verificationStatus, setVerificationStatus] = useState<RateCardVerificationStatus>("UNVERIFIED");
  const [verifiedOn, setVerifiedOn] = useState("");
  const [plannedCases, setPlannedCases] = useState("3");
  const [plannedJudge, setPlannedJudge] = useState("2");
  const [executionMode, setExecutionMode] = useState<ExecutionCostMode>("PAID_LIVE");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [proj, st, rcs, us] = await Promise.all([
        getProject(projectId),
        getLiveStatus(projectId),
        listRateCards(projectId),
        getUsageAnalytics(projectId),
      ]);
      setProject(proj);
      setStatus(st);
      setRateCards(rcs);
      setUsage(us);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load live analytics.");
    }
  }, [projectId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAddRateCard(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      await createRateCard(projectId, {
        provider,
        model_id: modelId,
        input_price_per_million: inPrice.trim() ? inPrice.trim() : null,
        output_price_per_million: outPrice.trim() ? outPrice.trim() : null,
        pricing_source: source,
        verification_status: verificationStatus,
        verified_on: verifiedOn.trim() ? verifiedOn.trim() : null,
      });
      setModelId("");
      setInPrice("");
      setOutPrice("");
      setSource("");
      setVerificationStatus("UNVERIFIED");
      setVerifiedOn("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to register rate card.");
    }
  }

  async function handlePreviewBudget(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    try {
      const bp = await previewBudget(projectId, {
        planned_cases: Number(plannedCases) || 1,
        planned_judge_calls: Number(plannedJudge) || 0,
        estimated_input_tokens_per_call: 400,
        estimated_output_tokens_per_call: 200,
        rate_card_id: rateCards[0]?.id,
        execution_mode: executionMode,
      });
      setBudget(bp);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to preview budget.");
    }
  }

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to="/projects" className="muted">&larr; Back to projects</Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            {project ? `${project.name} — Live & Analytics` : "Live & Analytics"}
          </h1>
          <p className="muted">
            Provider execution permissions, versioned rate cards, budget admission, and measured usage.
          </p>
        </div>
        <span className={`badge ${status?.enable_live_eval ? "badge-archived" : "badge-owner"}`}>
          LIVE EVAL: {status?.enable_live_eval ? "ENABLED" : "DISABLED"}
        </span>
      </div>

      <ProjectNav projectId={projectId} />

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      {status && (
        <section className="card">
          <h2>Provider execution guardrails</h2>
          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
            <span className="badge">ENABLE_LIVE_EVAL: {String(status.enable_live_eval)}</span>
            <span className="badge">ENABLE_LIVE_JUDGE: {String(status.enable_live_judge)}</span>
            <span className="badge">ENABLE_FINSIGHT_LIVE: {String(status.enable_finsight_live)}</span>
            <span className="badge">Groq configured: {String(status.groq_configured)}</span>
            <span className="badge">Max live calls: {status.max_live_model_calls}</span>
            <span className="badge">Max cost USD: ${status.max_run_cost_usd}</span>
          </div>
        </section>
      )}

      {usage && (
        <section className="card">
          <h2>Measured usage & latency summary</h2>
          <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
            <div><strong>Usage records:</strong> {usage.usage_record_count}</div>
            <div><strong>Input tokens:</strong> {usage.total_input_tokens ?? "Unknown / None"}</div>
            <div><strong>Output tokens:</strong> {usage.total_output_tokens ?? "Unknown / None"}</div>
            <div><strong>Estimated cost:</strong> {usage.estimated_cost_usd ? `$${usage.estimated_cost_usd}` : "Unknown"} ({usage.cost_status})</div>
            <div>
              <strong>Attempt latency (n={usage.attempt_latency.sample_count}):</strong>{" "}
              P50 {usage.attempt_latency.p50_ms ?? "N/A"} ms · P95 {usage.attempt_latency.p95_ms ?? "N/A"} ms
              {usage.attempt_latency.small_sample_warning && " (small sample)"}
            </div>
          </div>
          {usage.by_role && usage.usage_record_count > 0 && (
            <div className="muted" style={{ marginTop: "0.5rem" }}>
              TARGET: {usage.by_role.TARGET?.usage_record_count ?? 0} calls (
              {usage.by_role.TARGET?.total_input_tokens ?? "Unknown"} in /{" "}
              {usage.by_role.TARGET?.total_output_tokens ?? "Unknown"} out) · JUDGE:{" "}
              {usage.by_role.JUDGE?.usage_record_count ?? 0} calls (
              {usage.by_role.JUDGE?.total_input_tokens ?? "Unknown"} in /{" "}
              {usage.by_role.JUDGE?.total_output_tokens ?? "Unknown"} out)
            </div>
          )}
        </section>
      )}

      <section className="card">
        <h2>Pre-dispatch budget preview</h2>
        <form className="inline-form" onSubmit={handlePreviewBudget}>
          <div className="field">
            <label htmlFor="bp-mode">Execution mode</label>
            <select
              id="bp-mode"
              value={executionMode}
              onChange={(e) => setExecutionMode(e.target.value as ExecutionCostMode)}
            >
              <option value="PAID_LIVE">PAID_LIVE (strict budget)</option>
              <option value="OFFLINE_SIMULATION">OFFLINE_SIMULATION (preview only)</option>
              <option value="VERIFIED_FREE_QUOTA">VERIFIED_FREE_QUOTA (requires $0 verified card)</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="bp-cases">Planned target calls</label>
            <input id="bp-cases" type="number" min={1} max={500} value={plannedCases} onChange={(e) => setPlannedCases(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="bp-judge">Planned judge calls</label>
            <input id="bp-judge" type="number" min={0} max={500} value={plannedJudge} onChange={(e) => setPlannedJudge(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary">Check budget</button>
        </form>
        {budget && (
          <div style={{ marginTop: "0.75rem" }}>
            <span className={`badge ${budget.allowed ? "badge-owner" : "badge-archived"}`}>
              {budget.is_simulation
                ? budget.allowed
                  ? "SIMULATION ONLY"
                  : "SIMULATION OVER LIMIT"
                : budget.allowed
                  ? "ADMITTED"
                  : "BLOCKED"}
            </span>{" "}
            Mode: <strong>{budget.execution_mode}</strong> · Est. tokens: {budget.estimated_input_tokens} in / {budget.estimated_output_tokens} out · Est. cost:{" "}
            {budget.estimated_cost_usd ? `$${budget.estimated_cost_usd}` : "Unknown"} ({budget.cost_status})
            <div className="muted" style={{ marginTop: "0.35rem" }}>{budget.enforcement_note}</div>
            {budget.violations.length > 0 && (
              <ul style={{ marginTop: "0.35rem", color: "#b91c1c" }}>
                {budget.violations.map((v) => (
                  <li key={v}>{v}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      <section className="card">
        <h2>Versioned model rate cards</h2>
        <form className="inline-form" onSubmit={handleAddRateCard}>
          <div className="field">
            <label htmlFor="rc-prov">Provider</label>
            <input id="rc-prov" value={provider} onChange={(e) => setProvider(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="rc-model">Model ID</label>
            <input id="rc-model" value={modelId} onChange={(e) => setModelId(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="rc-in">Input $/1M</label>
            <input id="rc-in" value={inPrice} onChange={(e) => setInPrice(e.target.value)} placeholder="optional" />
          </div>
          <div className="field">
            <label htmlFor="rc-out">Output $/1M</label>
            <input id="rc-out" value={outPrice} onChange={(e) => setOutPrice(e.target.value)} placeholder="optional" />
          </div>
          <div className="field">
            <label htmlFor="rc-src">Pricing source</label>
            <input id="rc-src" value={source} onChange={(e) => setSource(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="rc-ver-status">Provenance</label>
            <select
              id="rc-ver-status"
              value={verificationStatus}
              onChange={(e) => setVerificationStatus(e.target.value as RateCardVerificationStatus)}
            >
              <option value="UNVERIFIED">UNVERIFIED</option>
              <option value="SYNTHETIC_TEST">SYNTHETIC_TEST</option>
              <option value="VERIFIED_PROVIDER">VERIFIED_PROVIDER</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="rc-ver-date">Verified on</label>
            <input
              id="rc-ver-date"
              type="date"
              value={verifiedOn}
              onChange={(e) => setVerifiedOn(e.target.value)}
              required={verificationStatus === "VERIFIED_PROVIDER"}
            />
          </div>
          <button type="submit" className="btn btn-primary">Add rate card</button>
        </form>
        {rateCards.length > 0 && (
          <table className="members-table" style={{ marginTop: "1rem" }}>
            <thead>
              <tr>
                <th>Provider</th>
                <th>Model</th>
                <th>Input $/1M</th>
                <th>Output $/1M</th>
                <th>Provenance</th>
                <th>Verified on</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {rateCards.map((rc) => (
                <tr key={rc.id}>
                  <td>{rc.provider}</td>
                  <td><code>{rc.model_id}</code></td>
                  <td>{rc.input_price_per_million ?? "Unknown"}</td>
                  <td>{rc.output_price_per_million ?? "Unknown"}</td>
                  <td>
                    <span className={`badge ${rc.verification_status === "VERIFIED_PROVIDER" ? "badge-owner" : "badge-archived"}`}>
                      {rc.verification_status}
                    </span>
                  </td>
                  <td>{rc.verified_on ?? "Not verified"}</td>
                  <td>{rc.pricing_source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
