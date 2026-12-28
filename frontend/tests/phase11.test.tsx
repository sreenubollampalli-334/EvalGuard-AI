import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { DeveloperIntegrationsPage } from "../src/pages/DeveloperIntegrationsPage";

vi.mock("../src/api/projects", () => ({
  getProject: vi.fn().mockResolvedValue({
    id: "proj-11",
    name: "Phase 11 Demo",
    slug: "phase-11-demo",
    description: null,
    owner_id: "u1",
    archived_at: null,
    created_at: "2026-12-28T00:00:00Z",
    updated_at: "2026-12-28T00:00:00Z",
  }),
}));

describe("Phase 11 Developer Integrations UI", () => {
  it("renders SDK install, CLI exit codes, and report formats without secrets", async () => {
    render(
      <MemoryRouter initialEntries={["/projects/proj-11/integrations"]}>
        <Routes>
          <Route path="/projects/:projectId/integrations" element={<DeveloperIntegrationsPage />} />
        </Routes>
      </MemoryRouter>
    );
    expect(await screen.findByText(/Phase 11 Demo — Developer Integrations/)).toBeInTheDocument();
    expect(screen.getByText(/pip install -e sdk/)).toBeInTheDocument();
    expect(screen.getByText(/evalguard-junit\.xml/)).toBeInTheDocument();
    expect(screen.getByText(/EVALGUARD_ACCESS_TOKEN/)).toBeInTheDocument();
  });
});
