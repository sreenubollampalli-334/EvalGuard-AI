import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../src/context/AuthContext";
import { LoginPage } from "../src/pages/LoginPage";
import { ProjectOverviewPage } from "../src/pages/ProjectOverviewPage";

vi.mock("../src/api/projects", () => ({
  getProject: vi.fn().mockResolvedValue({
    id: "p12",
    name: "Phase 12 Demo",
    slug: "phase-12-demo",
    description: null,
    owner_id: "u1",
    archived_at: null,
    created_at: "2026-12-28T00:00:00Z",
    updated_at: "2026-12-28T00:00:00Z",
  }),
  listProjects: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 }),
}));
vi.mock("../src/api/phase2", () => ({
  listTargets: vi.fn().mockResolvedValue({ items: [], total: 2, page: 1, page_size: 20 }),
  listDatasets: vi.fn().mockResolvedValue({ items: [], total: 1, page: 1, page_size: 20 }),
}));
vi.mock("../src/api/phase3", () => ({
  listRuns: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }),
}));
vi.mock("../src/api/phase5", () => ({
  listComparisons: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }),
}));
vi.mock("../src/api/phase8", () => ({
  listMutationCampaigns: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }),
}));

describe("Phase 12 Overview Dashboard & Auth UI", () => {
  it("renders empty-run state honestly with real inventory counts", async () => {
    render(
      <MemoryRouter initialEntries={["/projects/p12/overview"]}>
        <Routes>
          <Route path="/projects/:projectId/overview" element={<ProjectOverviewPage />} />
        </Routes>
      </MemoryRouter>
    );
    expect(await screen.findByText(/Phase 12 Demo — Overview/)).toBeInTheDocument();
    expect(screen.getByText("No evaluation runs have been executed in this project yet.")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });

  it("supports password visibility toggle on login page", async () => {
    const user = userEvent.setup();
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    );
    const pw = screen.getByLabelText("Password");
    expect(pw).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "Reveal field" }));
    expect(pw).toHaveAttribute("type", "text");
  });
});
