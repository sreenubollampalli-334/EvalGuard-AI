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

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("projects page states and creation", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("shows error state when projects fail to load", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({
          access_token: "tok",
          token_type: "bearer",
          expires_in: 900,
          user: mockUser,
        });
      }
      if (url === "/api/v1/projects") {
        return jsonResponse({ error: { message: "Database unavailable." } }, 503);
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/database unavailable/i);
  });

  it("creates a project and renders it in the list", async () => {
    const projects: Array<Record<string, unknown>> = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({
          access_token: "tok",
          token_type: "bearer",
          expires_in: 900,
          user: mockUser,
        });
      }
      if (url === "/api/v1/projects" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { name: string; description?: string };
        const created = {
          id: "p-1",
          owner_id: mockUser.id,
          name: body.name,
          description: body.description ?? null,
          slug: "finsight-eval",
          my_role: "OWNER",
          archived_at: null,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        };
        projects.push(created);
        return jsonResponse(created, 201);
      }
      if (url === "/api/v1/projects") {
        return jsonResponse({ items: projects, total: projects.length, page: 1, page_size: 20 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByText(/no projects yet/i)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/project name/i), "FinSight Eval");
    await userEvent.type(screen.getByLabelText(/description/i), "Initial workspace");
    await userEvent.click(screen.getByRole("button", { name: /create project/i }));

    expect(await screen.findByRole("link", { name: "FinSight Eval" })).toBeInTheDocument();
    expect(screen.getByText("OWNER")).toBeInTheDocument();
  });
});
