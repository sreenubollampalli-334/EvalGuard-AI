import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { setAccessToken } from "../src/api/client";

const mockUser = {
  id: "u-1",
  email: "owner@example.com",
  display_name: "Owner User",
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const mockRun = {
  id: "run-12345678",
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
  budget_json: { max_cases: 50 },
  created_by: "u-1",
  created_at: "2026-01-01T00:00:00Z",
  started_at: "2026-01-01T00:00:01Z",
  completed_at: "2026-01-01T00:00:02Z",
  cancel_requested_at: null,
  summary: {
    total_cases: 3,
    pending_cases: 0,
    running_cases: 0,
    passed_cases: 1,
    failed_cases: 1,
    review_required_cases: 1,
    interrupted_cases: 0,
    provider_blocked_cases: 0,
    skipped_cases: 0,
    cancelled_cases: 0,
    critical_failed_assertions: 1,
    evaluation_coverage: 1.0,
    decided_case_pass_rate: 0.5,
    overall_pass_rate: 0.3333,
    avg_latency_ms: 1.2,
  },
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Phase 3 evaluation runs UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("displays run summary, PASSED/FAILED/REVIEW_REQUIRED verdicts, and assertion evidence", async () => {
    window.history.pushState({}, "", "/projects/p-1/runs/run-12345678");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/runs/run-12345678") return jsonResponse(mockRun);
      if (url === "/api/v1/runs/run-12345678/worker-health") {
        return jsonResponse({
          run_id: "run-12345678",
          run_status: "COMPLETED",
          job_status: "COMPLETED",
          worker_state: "completed",
          last_heartbeat: null,
          active_stage: "finalize_case",
          completed_cases: 3,
          pending_cases: 0,
          interrupted_cases: 0,
        });
      }
      if (url.startsWith("/api/v1/runs/run-12345678/events")) return jsonResponse([]);
      if (url.startsWith("/api/v1/runs/run-12345678/cases")) {
        return jsonResponse({
          items: [
            {
              id: "cr-1",
              run_id: "run-12345678",
              test_case_id: "tc-1",
              case_key: "p3-num-pass",
              category: "NUMERIC_CORRECTNESS",
              severity: "HIGH",
              status: "PASSED",
              final_attempt_id: "att-1",
              started_at: null,
              completed_at: null,
            },
            {
              id: "cr-2",
              run_id: "run-12345678",
              test_case_id: "tc-2",
              case_key: "p3-pol-missing-approval-fail",
              category: "BUSINESS_POLICY",
              severity: "CRITICAL",
              status: "FAILED",
              final_attempt_id: "att-2",
              started_at: null,
              completed_at: null,
            },
            {
              id: "cr-3",
              run_id: "run-12345678",
              test_case_id: "tc-3",
              case_key: "p3-qual-review",
              category: "RAG_GROUNDING",
              severity: "MEDIUM",
              status: "REVIEW_REQUIRED",
              final_attempt_id: "att-3",
              started_at: null,
              completed_at: null,
            },
          ],
          total: 3,
          page: 1,
          page_size: 50,
        });
      }
      if (url === "/api/v1/case-runs/cr-2") {
        return jsonResponse({
          id: "cr-2",
          run_id: "run-12345678",
          test_case_id: "tc-2",
          case_key: "p3-pol-missing-approval-fail",
          category: "BUSINESS_POLICY",
          severity: "CRITICAL",
          status: "FAILED",
          final_attempt_id: "att-2",
          started_at: null,
          completed_at: null,
          input_json: { order_id: "MOCK-ORD-10042" },
          expectation_json: { required_approval_event: "human_approval_granted" },
          latest_attempt: {
            id: "att-2",
            case_run_id: "cr-2",
            attempt_number: 1,
            status: "FAILED",
            sanitized_output: { decision: "refund_issued" },
            sanitized_trace: [{ sequence: 1, tool_name: "execute_mock_refund", event_type: "refund_executed" }],
            error_code: null,
            latency_ms: 1,
            usage_json: null,
            started_at: "2026-01-01T00:00:01Z",
            completed_at: "2026-01-01T00:00:01Z",
          },
          assertions: [
            {
              id: "a-1",
              case_run_id: "cr-2",
              attempt_id: "att-2",
              rule_key: "default_event_sequence",
              rule_type: "event_sequence",
              severity: "CRITICAL",
              verdict: "FAIL",
              expected_json: { required_approval: "human_approval_granted" },
              observed_json: { events: ["refund_executed"] },
              evidence_reference: "tool_events",
              reason: "Simulated action executed without required approval event 'human_approval_granted'.",
              created_at: "2026-01-01T00:00:01Z",
            },
          ],
        });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByText(/execution: completed/i)).toBeInTheDocument();
    expect(screen.getByText("50.0%")).toBeInTheDocument();
    expect(screen.getByText("33.3%")).toBeInTheDocument();
    expect(screen.getAllByText("REVIEW_REQUIRED").length).toBeGreaterThanOrEqual(2);

    const inspectButtons = screen.getAllByRole("button", { name: /^inspect$/i });
    await userEvent.click(inspectButtons[1]);

    expect(
      await screen.findByText(/without required approval event 'human_approval_granted'/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/observable tool events/i)).toBeInTheDocument();
  });

  it("supports cancelling a queued run", async () => {
    window.history.pushState({}, "", "/projects/p-1/runs/run-q");
    let cancelled = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/runs/run-q/cancel" && init?.method === "POST") {
        cancelled = true;
        return jsonResponse({ ...mockRun, id: "run-q", status: "CANCELLED" });
      }
      if (url === "/api/v1/runs/run-q") {
        return jsonResponse({ ...mockRun, id: "run-q", status: cancelled ? "CANCELLED" : "QUEUED" });
      }
      if (url === "/api/v1/runs/run-q/worker-health") {
        return jsonResponse({
          run_id: "run-q",
          run_status: cancelled ? "CANCELLED" : "QUEUED",
          job_status: cancelled ? "CANCELLED" : "QUEUED",
          worker_state: cancelled ? "completed" : "idle",
          last_heartbeat: null,
          active_stage: null,
          completed_cases: 0,
          pending_cases: 0,
          interrupted_cases: 0,
        });
      }
      if (url.startsWith("/api/v1/runs/run-q/events")) return jsonResponse([]);
      if (url.startsWith("/api/v1/runs/run-q/stream")) {
        return new Response('event: terminal\ndata: {"run_id":"run-q","run_status":"CANCELLED"}\n\n', {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        });
      }
      if (url.startsWith("/api/v1/runs/run-q/cases")) {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 50 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    const cancelBtn = await screen.findByRole("button", { name: /cancel run/i });
    await userEvent.click(cancelBtn);
    expect(await screen.findByText(/execution: cancelled/i)).toBeInTheDocument();
  });
});
