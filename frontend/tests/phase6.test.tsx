import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { setAccessToken } from "../src/api/client";

const mockUser = {
  id: "u-1",
  email: "owner@example.com",
  display_name: "Owner",
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

describe("Phase 6 FinSight replay and mode UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("shows FINSIGHT target versions, replay artifact selector, live disabled notice, and mode badge", async () => {
    window.history.pushState({}, "", "/projects/p-6/runs");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(
          JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/projects/p-6") {
        return new Response(
          JSON.stringify({
            id: "p-6",
            owner_id: "u-1",
            name: "FinSight Eval",
            description: null,
            slug: "finsight-eval",
            my_role: "OWNER",
            archived_at: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-6/runs")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "run-fs-11112222",
                project_id: "p-6",
                target_version_id: "tv-fs-1",
                dataset_version_id: "dv-fs-1",
                evaluator_config_id: "ec-fs-1",
                mode: "FINSIGHT_REPLAY",
                status: "COMPLETED",
                target_config_hash: "abc",
                dataset_sha256: "def",
                evaluator_sha256: "ghi",
                idempotency_key: null,
                budget_json: { replay_key: "finsight_replay_baseline_v1" },
                created_by: "u-1",
                created_at: "2026-01-01T00:00:00Z",
                started_at: "2026-01-01T00:00:01Z",
                completed_at: "2026-01-01T00:00:02Z",
                cancel_requested_at: null,
                summary: {
                  total_cases: 12,
                  pending_cases: 0,
                  running_cases: 0,
                  passed_cases: 12,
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
                  avg_latency_ms: 450,
                },
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-6/targets")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "t-fs-1",
                project_id: "p-6",
                name: "FinSight AI",
                description: "Financial research app",
                target_type: "FINSIGHT",
                adapter_key: "finsight_replay",
                allowed_config_json: {},
                enabled: true,
                archived_at: null,
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/targets/t-fs-1/versions")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "tv-fs-1",
                target_id: "t-fs-1",
                version_label: "replay-baseline-v1",
                source_commit: "1796afd5",
                model_id: "openai/gpt-oss-120b",
                prompt_hash: null,
                config_json: {},
                config_hash: "abc",
                created_by: "u-1",
                created_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-6/datasets")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-6/evaluators")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/MODE: FINSIGHT_REPLAY/i)).toBeInTheDocument();
    });
    expect(screen.getByLabelText(/Execution mode/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Replay artifact/i)).toBeInTheDocument();
    expect(await screen.findByText("FINSIGHT_REPLAY")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Execution mode/i), {
      target: { value: "FINSIGHT_LIVE_LOCAL" },
    });
    expect(screen.getByRole("note")).toHaveTextContent(/ENABLE_FINSIGHT_LIVE=true/i);
  });
});
