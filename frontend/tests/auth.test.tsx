import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { setAccessToken } from "../src/api/client";

const mockUser = {
  id: "u-1",
  email: "alice@example.com",
  display_name: "Alice Tester",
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

describe("authentication flows and protected routes", () => {
  afterEach(() => {
    setAccessToken(null);
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated user to login and validates empty form", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ error: { message: "No cookie" } }, 401));
    render(<App />);

    expect(await screen.findByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/please enter both/i);
  });

  it("restores session via refresh cookie and supports logout", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({
          access_token: "restored-token",
          token_type: "bearer",
          expires_in: 900,
          user: mockUser,
        });
      }
      if (url === "/api/v1/projects") {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 20 });
      }
      if (url === "/api/v1/auth/logout") {
        return jsonResponse({ message: "Signed out successfully." });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByRole("heading", { name: /^projects$/i })).toBeInTheDocument();
    expect(screen.getByText(/no projects yet/i)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /sign out/i }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/logout",
      expect.objectContaining({ method: "POST" })
    );
  });

  it("registers a new user and navigates to projects", async () => {
    window.history.pushState({}, "", "/register");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        return jsonResponse({}, 401);
      }
      if (url === "/api/v1/auth/register") {
        return jsonResponse(mockUser, 201);
      }
      if (url === "/api/v1/auth/login") {
        return jsonResponse({
          access_token: "new-token",
          token_type: "bearer",
          expires_in: 900,
          user: mockUser,
        });
      }
      if (url === "/api/v1/projects") {
        return jsonResponse({ items: [], total: 0, page: 1, page_size: 20 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    expect(await screen.findByRole("heading", { name: /create account/i })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/display name/i), "Alice Tester");
    await userEvent.type(screen.getByLabelText(/email address/i), "alice@example.com");
    await userEvent.type(screen.getByLabelText(/password/i), "Password123");
    await userEvent.click(screen.getByRole("button", { name: /create account/i }));

    expect(await screen.findByRole("heading", { name: /^projects$/i })).toBeInTheDocument();
  });
});
