/**
 * The only way the app talks to the API. All requests go to same-origin `/api/v1/*`, which
 * Next.js rewrites to the FastAPI service, so auth cookies stay first-party.
 *
 * Handles: CSRF header on unsafe methods, one transparent session refresh on 401 (single-flight
 * across concurrent requests), and turning error envelopes into `ApiError`.
 */
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

export interface ApiErrorDetail {
  field: string;
  issue: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: ApiErrorDetail[] = [],
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const SESSION_EXPIRED_EVENT = "fittrack:session-expired";

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
// Endpoints where a 401 is an answer, not an expired session.
const NO_REFRESH_PATHS = [
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/register",
  "/api/v1/auth/forgot-password",
  "/api/v1/auth/reset-password",
  "/api/v1/auth/verify-email",
  "/api/v1/auth/restore-account",
  "/api/v1/auth/csrf",
];

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)(?:__Host-)?ft_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

let csrfPromise: Promise<string> | null = null;

async function ensureCsrfToken(): Promise<string> {
  const existing = readCsrfCookie();
  if (existing) return existing;
  csrfPromise ??= fetch("/api/v1/auth/csrf", { credentials: "same-origin" })
    .then((res) => res.json())
    .then((body: { data: { csrf_token: string } }) => body.data.csrf_token)
    .finally(() => {
      csrfPromise = null;
    });
  return csrfPromise;
}

let refreshPromise: Promise<boolean> | null = null;

function refreshSession(): Promise<boolean> {
  refreshPromise ??= (async () => {
    const token = await ensureCsrfToken();
    const res = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": token },
    });
    return res.ok;
  })()
    .catch(() => false)
    .finally(() => {
      refreshPromise = null;
    });
  return refreshPromise;
}

async function apiFetch(request: Request): Promise<Response> {
  if (UNSAFE_METHODS.has(request.method)) {
    request.headers.set("X-CSRF-Token", await ensureCsrfToken());
  }
  const retry = request.clone();
  const response = await fetch(request);
  const path = new URL(request.url, "http://local").pathname;
  if (response.status !== 401 || NO_REFRESH_PATHS.includes(path)) return response;

  if (await refreshSession()) return fetch(retry);
  if (typeof window !== "undefined") window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  return response;
}

/**
 * For responses openapi-fetch can't consume, such as server-sent event streams. Same CSRF and
 * session-refresh handling as `api`.
 */
export function authedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  return apiFetch(new Request(path, { credentials: "same-origin", ...init }));
}

export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? (process.env.API_INTERNAL_URL ?? "") : "",
  credentials: "same-origin",
  fetch: apiFetch,
});

interface ErrorEnvelope {
  error?: { code?: string; message?: string; details?: ApiErrorDetail[]; request_id?: string };
}

/**
 * Awaits an openapi-fetch call and returns the envelope's `data`, or throws `ApiError`.
 *
 *   const me = await unwrap(api.GET("/api/v1/users/me"));
 */
export async function unwrap<T>(
  call: Promise<{ data?: { data: T }; error?: unknown; response: Response }>,
): Promise<T> {
  let result: Awaited<typeof call>;
  try {
    result = await call;
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Can't reach FitTrack. Check your connection and try again.");
  }
  if (result.data !== undefined && result.response.ok) return result.data.data;

  const body = (result.error ?? {}) as ErrorEnvelope;
  const status = result.response.status;
  throw new ApiError(
    status,
    body.error?.code ?? (status >= 500 ? "INTERNAL_ERROR" : "HTTP_ERROR"),
    body.error?.message ??
      (status >= 500
        ? "FitTrack is having trouble right now. Please try again in a moment."
        : "The request couldn't be completed."),
    body.error?.details ?? [],
    body.error?.request_id,
  );
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Please try again.";
}
