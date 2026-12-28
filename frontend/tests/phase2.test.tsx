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

const mockProject = {
  id: "p-1",
  owner_id: "u-1",
  name: "Phase 2 Project",
  description: "Testing Phase 2 UI",
  slug: "phase-2-project",
  my_role: "OWNER",
  archived_at: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Phase 2 targets, datasets, and evaluators UI", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("registers a target and displays metadata-only status", async () => {
    const targets: Array<Record<string, unknown>> = [];
    window.history.pushState({}, "", "/projects/p-1/targets");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/projects/p-1") return jsonResponse(mockProject);
      if (url === "/api/v1/projects/p-1/targets" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { name: string; target_type: string; adapter_key: string };
        const t = {
          id: "t-1",
          project_id: "p-1",
          name: body.name,
          description: null,
          target_type: body.target_type,
          adapter_key: body.adapter_key,
          allowed_config_json: { mode: "metadata_only" },
          enabled: true,
          execution_status: "registration_only_phase3_planned",
          archived_at: null,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        };
        targets.push(t);
        return jsonResponse(t, 201);
      }
      if (url === "/api/v1/projects/p-1/targets") {
        return jsonResponse({ items: targets, total: targets.length, page: 1, page_size: 20 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByText(/no targets registered yet/i)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/target name/i), "Offline Fixture");
    await userEvent.click(screen.getByRole("button", { name: /register target/i }));

    expect(await screen.findByRole("link", { name: "Offline Fixture" })).toBeInTheDocument();
    expect(screen.getByText(/phase 3 offline engine planned/i)).toBeInTheDocument();
  });

  it("hides mutation forms for REVIEWER role on targets page", async () => {
    window.history.pushState({}, "", "/projects/p-1/targets");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/projects/p-1") {
        return jsonResponse({ ...mockProject, my_role: "REVIEWER" });
      }
      if (url === "/api/v1/projects/p-1/targets") {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 20 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByText(/no targets registered yet/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /register target/i })).not.toBeInTheDocument();
  });

  it("previews dataset import and displays validation errors when invalid", async () => {
    window.history.pushState({}, "", "/projects/p-1/datasets/ds-1");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/projects/p-1") return jsonResponse(mockProject);
      if (url === "/api/v1/datasets/ds-1") {
        return jsonResponse({
          id: "ds-1",
          project_id: "p-1",
          name: "Dev Set",
          description: null,
          archived_at: null,
          created_by: "u-1",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        });
      }
      if (url === "/api/v1/datasets/ds-1/versions") {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 20 });
      }
      if (url === "/api/v1/datasets/ds-1/import/preview" && init?.method === "POST") {
        return jsonResponse({
          format: "jsonl",
          valid: false,
          total_rows: 1,
          valid_case_count: 0,
          computed_sha256: null,
          errors: [{ row_number: 1, case_key: null, message: "Malformed JSONL: Expecting value" }],
          preview_cases: [],
        });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByRole("heading", { name: /dev set/i })).toBeInTheDocument();

    const textarea = screen.getByLabelText(/paste jsonl content/i);
    await userEvent.click(textarea);
    await userEvent.paste("{invalid");
    await userEvent.click(screen.getByRole("button", { name: /preview & validate/i }));

    expect(await screen.findByText(/validation failed: 1 error/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /publish snapshot/i })).toBeDisabled();
  });

  it("registers an immutable evaluator config", async () => {
    const configs: Array<Record<string, unknown>> = [];
    window.history.pushState({}, "", "/projects/p-1/evaluators");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({ access_token: "t", token_type: "bearer", expires_in: 900, user: mockUser });
      }
      if (url === "/api/v1/projects/p-1") return jsonResponse(mockProject);
      if (url === "/api/v1/projects/p-1/evaluators" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { name: string; rules: unknown[] };
        const rec = {
          id: "ev-1",
          project_id: "p-1",
          name: body.name,
          version_number: 1,
          config_json: { description: null, rules: body.rules },
          sha256: "a".repeat(64),
          created_by: "u-1",
          created_at: "2026-01-01T00:00:00Z",
        };
        configs.push(rec);
        return jsonResponse(rec, 201);
      }
      if (url === "/api/v1/projects/p-1/evaluators") {
        return jsonResponse({ items: configs, total: configs.length, page: 1, page_size: 20 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByText(/no evaluator configurations registered yet/i)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/config name/i), "Numeric Gate");
    await userEvent.click(screen.getByRole("button", { name: /register evaluator config/i }));

    expect(await screen.findByText("Numeric Gate")).toBeInTheDocument();
  });
});
