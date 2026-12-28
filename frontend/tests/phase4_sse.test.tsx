import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { setAccessToken } from "../src/api/client";
import { connectRunEventStream } from "../src/api/sse";

describe("Phase 4 SSE streaming and deduplication", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("deduplicates replayed SSE events and handles terminal closure", async () => {
    setAccessToken("tok-1");
    const encoder = new TextEncoder();
    const ssePayload = [
      'id: 1\nevent: run_event\ndata: {"id":1,"run_id":"r1","case_run_id":null,"event_type":"RUN_STARTED","sanitized_payload":{},"created_at":"2026-01-01T00:00:00Z"}\n\n',
      'id: 1\nevent: run_event\ndata: {"id":1,"run_id":"r1","case_run_id":null,"event_type":"RUN_STARTED","sanitized_payload":{},"created_at":"2026-01-01T00:00:00Z"}\n\n',
      'id: 2\nevent: run_event\ndata: {"id":2,"run_id":"r1","case_run_id":"c1","event_type":"GRAPH_NODE_COMPLETED","sanitized_payload":{"stage":"execute_target"},"created_at":"2026-01-01T00:00:01Z"}\n\n',
      'event: terminal\ndata: {"run_id":"r1","run_status":"COMPLETED"}\n\n',
    ].join("");

    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(ssePayload));
        controller.close();
      },
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } })
    );

    const received: number[] = [];
    let terminalSeen = false;
    const states: string[] = [];

    await new Promise<void>((resolve) => {
      connectRunEventStream("r1", 0, {
        onEvent: (ev) => received.push(ev.id),
        onTerminal: () => {
          terminalSeen = true;
          resolve();
        },
        onStateChange: (s) => states.push(s),
      });
    });

    expect(received).toEqual([1, 2]);
    expect(terminalSeen).toBe(true);
    expect(states).toContain("live");
    expect(states).toContain("closed");
  });

  it("renders LangGraph stages, worker health, progress bar, and event timeline", async () => {
    window.history.pushState({}, "", "/projects/p-1/runs/run-4");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(
          JSON.stringify({
            access_token: "t",
            token_type: "bearer",
            expires_in: 900,
            user: {
              id: "u-1",
              email: "owner@example.com",
              display_name: "Owner",
              is_active: true,
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/runs/run-4") {
        return new Response(
          JSON.stringify({
            id: "run-4",
            project_id: "p-1",
            target_version_id: "tv-1",
            dataset_version_id: "dv-1",
            evaluator_config_id: "ec-1",
            mode: "OFFLINE_FIXTURE",
            status: "COMPLETED",
            target_config_hash: "a".repeat(64),
            dataset_sha256: "b".repeat(64),
            evaluator_sha256: "c".repeat(64),
            idempotency_key: null,
            budget_json: {},
            created_by: "u-1",
            created_at: "2026-01-01T00:00:00Z",
            started_at: "2026-01-01T00:00:01Z",
            completed_at: "2026-01-01T00:00:02Z",
            cancel_requested_at: null,
            summary: {
              total_cases: 1,
              pending_cases: 0,
              running_cases: 0,
              passed_cases: 1,
              failed_cases: 0,
              review_required_cases: 0,
              interrupted_cases: 0,
              provider_blocked_cases: 0,
              skipped_cases: 0,
              cancelled_cases: 0,
              critical_failed_assertions: 0,
              evaluation_coverage: 1,
              decided_case_pass_rate: 1,
              overall_pass_rate: 1,
              avg_latency_ms: 1,
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/runs/run-4/worker-health") {
        return new Response(
          JSON.stringify({
            run_id: "run-4",
            run_status: "COMPLETED",
            job_status: "COMPLETED",
            worker_state: "completed",
            last_heartbeat: "2026-01-01T00:00:02Z",
            active_stage: "finalize_case",
            completed_cases: 1,
            pending_cases: 0,
            interrupted_cases: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/runs/run-4/events")) {
        return new Response(
          JSON.stringify([
            {
              id: 1,
              run_id: "run-4",
              case_run_id: "cr-1",
              event_type: "GRAPH_NODE_COMPLETED",
              sanitized_payload: { stage: "prepare_case" },
              created_at: "2026-01-01T00:00:01Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/runs/run-4/cases")) {
        return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 50 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("{}", { status: 404 });
    });

    render(<App />);
    expect(await screen.findByText(/worker: completed/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
    expect(screen.getByRole("heading", { name: /langgraph execution stages/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /execution event timeline/i })).toBeInTheDocument();
  });
});
