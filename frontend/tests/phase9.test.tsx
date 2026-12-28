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

describe("Phase 9 Advanced AI Evaluation UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("renders rubric form, SIMULATED_FIXTURE label, and calibration provenance", async () => {
    window.history.pushState({}, "", "/projects/p-9/advanced-eval");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return new Response(JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url === "/api/v1/projects/p-9") {
        return new Response(JSON.stringify({ id: "p-9", owner_id: "u-1", name: "Adv Eval Lab", description: null, slug: "adv-eval-lab", my_role: "OWNER", archived_at: null, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Adv Eval Lab — Advanced AI Evaluation/i)).toBeInTheDocument();
    });
    expect(screen.getByText("JUDGE: SIMULATED_FIXTURE (LIVE DISABLED)")).toBeInTheDocument();
    expect(screen.getByText(/synthetic_unreviewed/i)).toBeInTheDocument();
  });
});
