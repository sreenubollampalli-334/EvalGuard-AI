import type { ApiErrorBody, AuthTokenResponse } from "../types/api";

// Access token kept strictly in memory — never persisted in localStorage/sessionStorage.
let accessToken: string | null = null;
let inflightRefresh: Promise<AuthTokenResponse | null> | null = null;

export class ApiError extends Error {
  status: number;
  code: string;
  requestId: string | null;

  constructor(message: string, status: number, code = "api_error", requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

async function parseError(response: Response): Promise<ApiError> {
  let body: ApiErrorBody | null = null;
  try {
    body = (await response.json()) as ApiErrorBody;
  } catch {
    body = null;
  }
  const firstDetail = body?.error?.details?.[0]?.msg;
  const message =
    (firstDetail ? `${body?.error?.message || "Validation failed."} ${firstDetail}` : body?.error?.message) ||
    (response.status === 401
      ? "Authentication required."
      : `Request failed with status ${response.status}.`);
  return new ApiError(
    message,
    response.status,
    body?.error?.code ?? "api_error",
    body?.error?.request_id ?? response.headers.get("x-request-id")
  );
}

/**
 * Single-flight refresh token request.
 * Prevents multiple concurrent 401 responses from triggering simultaneous rotation
 * and false refresh token replay revocation.
 */
export async function refreshSession(): Promise<AuthTokenResponse | null> {
  if (inflightRefresh) {
    return inflightRefresh;
  }
  inflightRefresh = (async () => {
    try {
      const response = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
      });
      if (!response.ok) {
        setAccessToken(null);
        return null;
      }
      const data = (await response.json()) as AuthTokenResponse;
      setAccessToken(data.access_token);
      return data;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      inflightRefresh = null;
    }
  })();
  return inflightRefresh;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  { auth = true, retryOn401 = true }: { auth?: boolean; retryOn401?: boolean } = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (auth && accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: "include",
  });

  if (response.status === 401 && auth && retryOn401) {
    const refreshed = await refreshSession();
    if (refreshed) {
      return apiRequest<T>(path, options, { auth, retryOn401: false });
    }
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}
