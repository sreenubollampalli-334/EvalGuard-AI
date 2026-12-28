import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, getAccessToken, setAccessToken } from "../src/api/client";

describe("single-flight refresh coordination", () => {
  afterEach(() => {
    setAccessToken(null);
    vi.restoreAllMocks();
  });

  it("issues only one refresh request when multiple calls receive 401 simultaneously", async () => {
    setAccessToken("expired-token");
    let refreshCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url === "/api/v1/auth/refresh") {
        refreshCalls += 1;
        await new Promise((r) => setTimeout(r, 20));
        return new Response(
          JSON.stringify({
            access_token: "fresh-token",
            token_type: "bearer",
            expires_in: 900,
            user: {
              id: "u1",
              email: "a@example.com",
              display_name: "Alice",
              is_active: true,
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      const headers = new Headers(init?.headers);
      if (headers.get("Authorization") === "Bearer fresh-token") {
        return new Response(JSON.stringify({ ok: url }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ error: { code: "token_expired", message: "Expired" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    });

    const [a, b] = await Promise.all([
      apiRequest<{ ok: string }>("/api/v1/projects"),
      apiRequest<{ ok: string }>("/api/v1/auth/me"),
    ]);

    expect(refreshCalls).toBe(1);
    expect(getAccessToken()).toBe("fresh-token");
    expect(a.ok).toBe("/api/v1/projects");
    expect(b.ok).toBe("/api/v1/auth/me");
    expect(fetchMock).toHaveBeenCalled();
  });
});
