import { render, screen } from "@testing-library/react";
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

describe("Phase 5 comparison, release gate, and attribution UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("renders baseline vs candidate chart, regressions, attribution, and NO_GO gate", async () => {
    window.history.pushState({}, "", "/projects/p-1/comparisons/comp-1");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(
          JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/projects/p-1") {
        return new Response(
          JSON.stringify({
            id: "p-1",
            owner_id: "u-1",
            name: "Gov Project",
            description: null,
            slug: "gov-project",
            my_role: "OWNER",
            archived_at: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/comparisons/comp-1") {
        return new Response(
          JSON.stringify({
            id: "comp-1",
            project_id: "p-1",
            baseline_run_id: "run-base-1234",
            candidate_run_id: "run-cand-5678",
            algorithm_version: "v1.0",
            immutable_summary_json: {
              algorithm_version: "v1.0",
              compatible_scope: true,
              total_planned_cases: 5,
              matched_cases: 5,
              unmatched_cases: 0,
              regression_count: 3,
              improvement_count: 1,
              unchanged_pass_count: 1,
              unchanged_fail_count: 0,
              coverage_regression_count: 0,
              coverage_recovery_count: 0,
              unresolved_case_count: 0,
              critical_failed_assertions: 1,
              newly_introduced_critical_failures: 1,
              missing_critical_evidence_count: 1,
              baseline_decided_pass_rate: 0.8,
              candidate_decided_pass_rate: 0.4,
              candidate_overall_pass_rate: 0.4,
              baseline_evaluation_coverage: 1.0,
              candidate_evaluation_coverage: 1.0,
              pass_rate_delta_pp: -40.0,
              baseline_avg_latency_ms: 1,
              baseline_latency_samples: 5,
              candidate_avg_latency_ms: 1,
              candidate_latency_samples: 5,
              cost_usd: null,
              cost_note: "Offline",
            },
            created_by: "u-1",
            created_at: "2026-01-01T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/comparisons/comp-1/cases")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "cr-1",
                comparison_id: "comp-1",
                test_case_id: "tc-1",
                baseline_case_run_id: "b1",
                candidate_case_run_id: "c1",
                baseline_status: "PASSED",
                candidate_status: "FAILED",
                classification: "REGRESSION",
                criticality: "CRITICAL",
                sanitized_evidence_difference: {
                  case_key: "p5-pol-refund",
                  attributions: [
                    {
                      category: "MISSING_APPROVAL",
                      severity: "CRITICAL",
                      rule_key: "default_event_sequence",
                      evidence_reference: "tool_events",
                      observed_fact: "Missing approval",
                    },
                  ],
                },
              },
            ],
            total: 1,
            page: 1,
            page_size: 50,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/projects/p-1/release-policies") {
        return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url === "/api/v1/comparisons/comp-1/release-decisions") {
        return new Response(
          JSON.stringify([
            {
              id: "dec-1",
              project_id: "p-1",
              comparison_id: "comp-1",
              release_policy_id: "pol-1",
              recommendation: "NO_GO",
              reasons_json: [
                { rule: "critical_failure_gate", status: "FAIL", message: "1 critical failure." },
              ],
              review_snapshot_hash: "x".repeat(64),
              sign_off_status: "NOT_APPROVED",
              signed_off_by: null,
              sign_off_reason: null,
              signed_off_at: null,
              created_by: "u-1",
              created_at: "2026-01-01T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });

    render(<App />);
    expect(await screen.findByText(/gate: no_go/i)).toBeInTheDocument();
    expect(screen.getByText(/-40 pp/i)).toBeInTheDocument();
    expect(screen.getByText(/MISSING_APPROVAL/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /baseline pass rate 80.0 percent/i })).toBeInTheDocument();
  });
});
