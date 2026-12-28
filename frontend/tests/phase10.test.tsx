import { render, screen, waitFor } from "@testing-library/react";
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

describe("Phase 10 Live & Analytics UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("renders disabled-by-default live status, unknown cost honesty, and budget preview", async () => {
    window.history.pushState({}, "", "/projects/p-10/analytics");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url === "/api/v1/projects/p-10") {
        return new Response(JSON.stringify({ id: "p-10", owner_id: "u-1", name: "Analytics Lab", description: null, slug: "analytics-lab", my_role: "OWNER", archived_at: null, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.endsWith("/analytics/status")) {
        return new Response(JSON.stringify({ enable_live_eval: false, enable_live_judge: false, enable_finsight_live: false, groq_configured: false, groq_model: null, gemini_configured: false, max_live_model_calls: 20, max_run_cost_usd: "0.0", request_timeout_seconds: 30 }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.endsWith("/analytics/usage")) {
        return new Response(JSON.stringify({ usage_record_count: 0, total_input_tokens: null, total_output_tokens: null, estimated_cost_usd: null, cost_status: "UNKNOWN_OR_NO_LIVE_USAGE", attempt_latency: { sample_count: 0, min_ms: null, max_ms: null, mean_ms: null, p50_ms: null, p95_ms: null, small_sample_warning: false } }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Analytics Lab — Live & Analytics/i)).toBeInTheDocument();
    });
    expect(screen.getByText("LIVE EVAL: DISABLED")).toBeInTheDocument();
    expect(screen.getByText(/UNKNOWN_OR_NO_LIVE_USAGE/i)).toBeInTheDocument();
  });
});
