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

describe("Phase 8 Mutation & Consistency UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("renders Mutation Testing page with campaign metrics and KILLED/SURVIVED counts", async () => {
    window.history.pushState({}, "", "/projects/p-8/mutations");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url === "/api/v1/projects/p-8") {
        return new Response(JSON.stringify({ id: "p-8", owner_id: "u-1", name: "Mutation Lab", description: null, slug: "mutation-lab", my_role: "OWNER", archived_at: null, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.startsWith("/api/v1/projects/p-8/mutation-campaigns")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "camp-11112222",
                project_id: "p-8",
                baseline_target_version_id: "tv-1",
                dataset_version_id: "dv-1",
                evaluator_config_id: "ec-1",
                baseline_run_id: "r-base",
                mode: "MOCK_AGENT_SANDBOX",
                status: "COMPLETED",
                max_mutants: 10,
                max_case_executions: 200,
                config_hash: "abc",
                created_at: "2026-01-01T00:00:00Z",
                completed_at: "2026-01-01T00:01:00Z",
                metrics: {
                  total_mutations: 4,
                  attempted_mutations: 4,
                  killed: 3,
                  survived: 1,
                  unresolved: 0,
                  invalid: 0,
                  equivalent: 0,
                  mutation_score_pct: 75.0,
                  evaluated_coverage_pct: 100.0,
                  critical_detection_rate_pct: 100.0,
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
      return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Mutation Lab — Mutation Testing/i)).toBeInTheDocument();
    });
    expect(screen.getByText("75.0%")).toBeInTheDocument();
    expect(screen.getByText("3 / 1 / 0")).toBeInTheDocument();
  });

  it("renders Consistency Testing page with repeat group header", async () => {
    window.history.pushState({}, "", "/projects/p-8/consistency");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url === "/api/v1/projects/p-8") {
        return new Response(JSON.stringify({ id: "p-8", owner_id: "u-1", name: "Mutation Lab", description: null, slug: "mutation-lab", my_role: "OWNER", archived_at: null, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Mutation Lab — Consistency Testing/i)).toBeInTheDocument();
    });
    expect(screen.getByText("SIMULATED VARIABILITY")).toBeInTheDocument();
  });
});
