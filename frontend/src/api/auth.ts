import { apiRequest, refreshSession, setAccessToken } from "./client";
import type { AuthTokenResponse, User } from "../types/api";

export async function registerUser(payload: {
  email: string;
  display_name: string;
  password: string;
}): Promise<User> {
  return apiRequest<User>(
    "/api/v1/auth/register",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    { auth: false, retryOn401: false }
  );
}

export async function loginUser(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  const data = await apiRequest<AuthTokenResponse>(
    "/api/v1/auth/login",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    { auth: false, retryOn401: false }
  );
  setAccessToken(data.access_token);
  return data;
}

export async function restoreSession(): Promise<AuthTokenResponse | null> {
  return refreshSession();
}

export async function logoutUser(): Promise<void> {
  try {
    await apiRequest<{ message: string }>(
      "/api/v1/auth/logout",
      { method: "POST" },
      { auth: false, retryOn401: false }
    );
  } finally {
    setAccessToken(null);
  }
}

export async function fetchCurrentUser(): Promise<User> {
  return apiRequest<User>("/api/v1/auth/me");
}
