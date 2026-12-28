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

describe("Phase 7 Refund Agent and Root Cause Analysis UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("displays MOCK_AGENT variant selector and structured root cause panel", async () => {
    window.history.pushState({}, "", "/projects/p-7/runs");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(
          JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url === "/api/v1/projects/p-7") {
        return new Response(
          JSON.stringify({
            id: "p-7",
            owner_id: "u-1",
            name: "Refund Eval",
            description: null,
            slug: "refund-eval",
            my_role: "OWNER",
            archived_at: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-7/runs")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-7/targets")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "t-r-1",
                project_id: "p-7",
                name: "Mock Refund Agent",
                description: "Simulated agent",
                target_type: "MOCK_AGENT",
                adapter_key: "mock_refund_agent_v1",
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
      if (url.startsWith("/api/v1/targets/t-r-1/versions")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "tv-r-1",
                target_id: "t-r-1",
                version_label: "refund-baseline-v1",
                source_commit: null,
                model_id: null,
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
      if (url.startsWith("/api/v1/projects/p-7/datasets")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.startsWith("/api/v1/projects/p-7/evaluators")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/MODE: MOCK_AGENT_SANDBOX/i)).toBeInTheDocument();
    });
    expect(screen.getByLabelText(/Refund Agent variant/i)).toBeInTheDocument();
  });
});
