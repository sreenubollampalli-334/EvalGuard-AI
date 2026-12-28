import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  cancelRun,
  getCaseRunDetail,
  getRun,
  getWorkerHealth,
  listRunCases,
  listRunEvents,
  type WorkerHealth,
} from "../api/phase3";
import { connectRunEventStream, type StreamConnectionState } from "../api/sse";
import { ProjectNav } from "../components/ProjectNav";
import type {
  CaseRunDetail,
  CaseRunStatus,
  CaseRunSummary,
  Run,
  RunEventItem,
} from "../types/phase3";

const GRAPH_STAGES = [
  "prepare_case",
  "execute_target",
  "classify_error",
  "normalize_result",
  "evaluate_deterministic",
  "aggregate_assertions",
  "finalize_case",
] as const;

function fmtPct(value: number | null): string {
  return value === null ? "N/A" : `${(value * 100).toFixed(1)}%`;
}

const STREAM_LABELS: Record<StreamConnectionState, string> = {
  connecting: "Connecting…",
  live: "Live SSE",
  reconnecting: "Reconnecting…",
  polling: "Polling fallback",
  closed: "Stream closed",
};

export function RunDetailPage() {
  const { projectId = "", runId = "" } = useParams();
  const [run, setRun] = useState<Run | null>(null);
  const [workerHealth, setWorkerHealth] = useState<WorkerHealth | null>(null);
  const [cases, setCases] = useState<CaseRunSummary[]>([]);
  const [events, setEvents] = useState<RunEventItem[]>([]);
  const [streamState, setStreamState] = useState<StreamConnectionState>("connecting");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [selected, setSelected] = useState<CaseRunDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const seenEventIds = useRef<Set<number>>(new Set());

  const loadSnapshot = useCallback(async () => {
    try {
      const [r, c, wh, ev] = await Promise.all([
        getRun(runId),
        listRunCases(runId, (statusFilter as CaseRunStatus) || undefined),
        getWorkerHealth(runId),
        listRunEvents(runId, 0),
      ]);
      setRun(r);
      setCases(c.items);
      setWorkerHealth(wh);
      const unique: RunEventItem[] = [];
      seenEventIds.current = new Set();
      for (const item of ev) {
        if (!seenEventIds.current.has(item.id)) {
          seenEventIds.current.add(item.id);
          unique.push(item);
        }
      }
      setEvents(unique);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load run.");
    } finally {
      setLoading(false);
    }
  }, [runId, statusFilter]);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  // Connect authenticated fetch-based SSE stream while run is active.
  useEffect(() => {
    if (!run || (run.status !== "QUEUED" && run.status !== "RUNNING")) {
      setStreamState("closed");
      return;
    }
    const lastId = events.length > 0 ? events[events.length - 1].id : 0;
    const disconnect = connectRunEventStream(runId, lastId, {
      onStateChange: setStreamState,
      onEvent: (incoming) => {
        if (seenEventIds.current.has(incoming.id)) return;
        seenEventIds.current.add(incoming.id);
        setEvents((prev) => [...prev, incoming].slice(-300));
        if (
          incoming.event_type === "CASE_COMPLETED" ||
          incoming.event_type === "RUN_COMPLETED" ||
          incoming.event_type === "RUN_CANCELLED" ||
          incoming.event_type === "CASE_INTERRUPTED"
        ) {
          void loadSnapshot();
        }
      },
      onTerminal: () => {
        void loadSnapshot();
      },
    });
    return disconnect;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run?.id, run?.status, runId]);

  // Fallback polling only if SSE drops into polling mode.
  useEffect(() => {
    if (streamState !== "polling" || !run) return;
    if (run.status !== "QUEUED" && run.status !== "RUNNING") return;
    const timer = setInterval(() => {
      void loadSnapshot();
    }, 2000);
    return () => clearInterval(timer);
  }, [streamState, run, loadSnapshot]);

  const stageStates = useMemo(() => {
    const map: Record<string, "idle" | "active" | "completed" | "failed"> = {};
    for (const s of GRAPH_STAGES) map[s] = "idle";
    for (const ev of events) {
      const stage = String(ev.sanitized_payload?.stage || "");
      if (!stage || !(stage in map)) continue;
      if (ev.event_type === "GRAPH_NODE_STARTED") map[stage] = "active";
      else if (ev.event_type === "GRAPH_NODE_COMPLETED") map[stage] = "completed";
      else if (ev.event_type === "GRAPH_NODE_FAILED") map[stage] = "failed";
    }
    return map;
  }, [events]);

  async function handleInspect(caseRunId: string) {
    setError(null);
    try {
      const detail = await getCaseRunDetail(caseRunId);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to load case details.");
    }
  }

  async function handleCancel() {
    setError(null);
    try {
      const updated = await cancelRun(runId);
      setRun(updated);
      await loadSnapshot();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to cancel run.");
    }
  }

  if (loading) {
    return (
      <div className="card empty-state" role="status">
        Loading run results...
      </div>
    );
  }

  if (!run) {
    return (
      <div className="card stack">
        <div className="alert alert-error" role="alert">
          {error || "Run not found."}
        </div>
        <Link to={`/projects/${projectId}/runs`} className="btn btn-secondary">
          Back to runs
        </Link>
      </div>
    );
  }

  const s = run.summary;
  const active = run.status === "QUEUED" || run.status === "RUNNING";
  const completedCount = s
    ? s.passed_cases +
      s.failed_cases +
      s.review_required_cases +
      s.interrupted_cases +
      s.skipped_cases +
      s.cancelled_cases
    : 0;
  const progressPct = s && s.total_cases > 0 ? Math.round((completedCount / s.total_cases) * 100) : 0;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <Link to={`/projects/${projectId}/runs`} className="muted">
            &larr; Back to runs
          </Link>
          <h1 style={{ marginTop: "0.35rem" }}>
            Run <code>{run.id.slice(0, 8)}</code>
          </h1>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
            <span className="badge badge-owner">Execution: {run.status}</span>
            <span className="badge">{run.mode}</span>
            <span className="badge" aria-live="polite">
              {STREAM_LABELS[streamState]}
            </span>
            {workerHealth && (
              <span className="badge">Worker: {workerHealth.worker_state}</span>
            )}
          </div>
          <p className="muted" style={{ marginTop: "0.25rem" }}>
            <strong>COMPLETED</strong> means execution finished — inspect case verdicts below for
            target quality.
          </p>
        </div>
        {active && (
          <button type="button" className="btn btn-danger" onClick={handleCancel}>
            Cancel run
          </button>
        )}
      </div>

      <ProjectNav projectId={projectId} />

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {s && (
        <section className="card" aria-labelledby="summary-heading">
          <div className="page-header" style={{ marginBottom: "0.25rem" }}>
            <h2 id="summary-heading" style={{ margin: 0 }}>
              Persisted run progress & summary
            </h2>
            <span className="muted">
              {completedCount} / {s.total_cases} cases finished ({progressPct}%)
            </span>
          </div>
          <div
            className="progress-track"
            role="progressbar"
            aria-valuenow={progressPct}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div className="progress-fill" style={{ width: `${progressPct}%` }} />
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
              gap: "0.75rem",
            }}
          >
            <div>
              <div className="muted">Total planned</div>
              <strong>{s.total_cases}</strong>
            </div>
            <div>
              <div className="muted">Passed</div>
              <strong>{s.passed_cases}</strong>
            </div>
            <div>
              <div className="muted">Failed</div>
              <strong>{s.failed_cases}</strong>
            </div>
            <div>
              <div className="muted">Review required</div>
              <strong>{s.review_required_cases}</strong>
            </div>
            <div>
              <div className="muted">Interrupted</div>
              <strong>{s.interrupted_cases}</strong>
            </div>
            <div>
              <div className="muted">Critical failed</div>
              <strong>{s.critical_failed_assertions}</strong>
            </div>
            <div>
              <div className="muted">Coverage</div>
              <strong>{fmtPct(s.evaluation_coverage)}</strong>
            </div>
            <div>
              <div className="muted">Decided pass rate</div>
              <strong>{fmtPct(s.decided_case_pass_rate)}</strong>
            </div>
            <div>
              <div className="muted">Overall pass rate</div>
              <strong>{fmtPct(s.overall_pass_rate)}</strong>
            </div>
          </div>
        </section>
      )}

      <section className="card" aria-labelledby="graph-stages-heading">
        <h2 id="graph-stages-heading">LangGraph execution stages</h2>
        <div className="stage-strip" role="list" aria-label="Graph execution stages">
          {GRAPH_STAGES.map((stage) => {
            const st = stageStates[stage];
            const cls =
              st === "completed"
                ? "stage-pill stage-pill-completed"
                : st === "active"
                  ? "stage-pill stage-pill-active"
                  : st === "failed"
                    ? "stage-pill stage-pill-failed"
                    : "stage-pill";
            return (
              <span key={stage} role="listitem" className={cls}>
                {stage}
              </span>
            );
          })}
        </div>
      </section>

      <section className="card" aria-labelledby="cases-results-heading">
        <div className="page-header" style={{ marginBottom: "1rem" }}>
          <h2 id="cases-results-heading">Case results</h2>
          <select
            aria-label="Filter case results by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{
              padding: "0.4rem 0.6rem",
              borderRadius: "6px",
              border: "1px solid var(--color-border)",
            }}
          >
            <option value="">All statuses</option>
            <option value="PASSED">PASSED</option>
            <option value="FAILED">FAILED</option>
            <option value="REVIEW_REQUIRED">REVIEW_REQUIRED</option>
            <option value="INTERRUPTED">INTERRUPTED</option>
            <option value="CANCELLED">CANCELLED</option>
            <option value="PENDING">PENDING</option>
          </select>
        </div>

        <table className="members-table">
          <thead>
            <tr>
              <th>Case key</th>
              <th>Category</th>
              <th>Severity</th>
              <th>Verdict</th>
              <th>Evidence</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((c) => (
              <tr key={c.id}>
                <td>
                  <code>{c.case_key}</code>
                </td>
                <td>{c.category}</td>
                <td>
                  <span className="badge">{c.severity}</span>
                </td>
                <td>
                  <span
                    className={`badge ${
                      c.status === "FAILED"
                        ? "badge-archived"
                        : c.status === "PASSED"
                          ? "badge-owner"
                          : ""
                    }`}
                  >
                    {c.status}
                  </span>
                </td>
                <td>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => void handleInspect(c.id)}
                  >
                    Inspect
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {selected && (
        <section
          className="card"
          aria-labelledby="case-detail-heading"
          style={{ background: "var(--color-surface-alt)" }}
        >
          <div className="page-header" style={{ marginBottom: "0.75rem" }}>
            <h2 id="case-detail-heading">
              Case <code>{selected.case_key}</code> — {selected.status}
            </h2>
            <button type="button" className="btn btn-secondary" onClick={() => setSelected(null)}>
              Close
            </button>
          </div>

          <h3>Assertions</h3>
          {selected.assertions.map((a) => (
            <div key={a.id} className="card" style={{ marginBottom: "0.75rem" }}>
              <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                <strong>{a.rule_key}</strong>
                <span className="badge">{a.rule_type}</span>
                <span className="badge">{a.severity}</span>
                <span
                  className={`badge ${
                    a.verdict === "FAIL"
                      ? "badge-archived"
                      : a.verdict === "PASS"
                        ? "badge-owner"
                        : ""
                  }`}
                >
                  {a.verdict}
                </span>
              </div>
              <p style={{ margin: "0.4rem 0" }}>{a.reason}</p>
              <div className="muted" style={{ fontSize: "0.84rem" }}>
                Expected: <code>{JSON.stringify(a.expected_json)}</code> · Observed:{" "}
                <code>{JSON.stringify(a.observed_json)}</code>
              </div>
            </div>
          ))}

          {selected.root_cause_findings && selected.root_cause_findings.length > 0 && (
            <div style={{ marginTop: "1rem", marginBottom: "1rem" }}>
              <h3>Root cause analysis</h3>
              {selected.root_cause_findings.map((rca, idx) => (
                <div
                  key={`${rca.rule_key}-${idx}`}
                  className="card"
                  style={{ marginBottom: "0.75rem", borderLeft: "4px solid var(--color-danger, #b42318)" }}
                >
                  <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                    <strong>{rca.category}</strong>
                    <span className="badge badge-archived">{rca.severity}</span>
                    <span className="badge">Stage: {rca.affected_stage}</span>
                    <span className="badge">Confidence: {rca.confidence}</span>
                  </div>
                  <p style={{ margin: "0.4rem 0" }}>
                    <strong>Observed fact:</strong> {rca.observed_fact}
                  </p>
                  {rca.suspected_cause && (
                    <p style={{ margin: "0.25rem 0" }}>
                      <strong>Suspected cause:</strong> {rca.suspected_cause}
                    </p>
                  )}
                  <p className="muted" style={{ margin: "0.25rem 0", fontSize: "0.86rem" }}>
                    <strong>Suggested investigation:</strong> {rca.suggested_investigation} (Evidence:{" "}
                    <code>{rca.evidence_reference}</code>)
                  </p>
                </div>
              ))}
            </div>
          )}

          {selected.latest_attempt?.sanitized_trace &&
            selected.latest_attempt.sanitized_trace.length > 0 && (
              <>
                <h3>Observable tool events</h3>
                <pre style={{ overflowX: "auto", fontSize: "0.84rem" }}>
                  {JSON.stringify(selected.latest_attempt.sanitized_trace, null, 2)}
                </pre>
              </>
            )}
        </section>
      )}

      <section className="card" aria-labelledby="timeline-heading">
        <h2 id="timeline-heading">Execution event timeline ({events.length})</h2>
        {events.length === 0 ? (
          <div className="empty-state">No execution events recorded yet.</div>
        ) : (
          <ul className="timeline-list">
            {events.slice(-40).reverse().map((ev) => (
              <li key={ev.id} className="timeline-item">
                <code>#{ev.id}</code>
                <strong>{ev.event_type}</strong>
                {ev.sanitized_payload?.stage != null && (
                  <span className="badge">{String(ev.sanitized_payload.stage)}</span>
                )}
                {ev.sanitized_payload?.case_key != null && (
                  <code>{String(ev.sanitized_payload.case_key)}</code>
                )}
                <span className="muted" style={{ marginLeft: "auto" }}>
                  {new Date(ev.created_at).toLocaleTimeString()}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
