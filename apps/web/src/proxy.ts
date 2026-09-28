import { NextResponse, type NextRequest } from "next/server";

/**
 * Route gating for UX only: sends signed-out visitors to /login and signed-in visitors away from
 * login/register. Real authorization happens in the API on every request.
 *
 * `ft_session` is a no-secret hint cookie the API sets alongside the session (the refresh cookie
 * itself is scoped to /api/v1/auth, so page requests can't see it).
 */
const PROTECTED_PREFIXES = [
  "/dashboard",
  "/onboarding",
  "/nutrition",
  "/workouts",
  "/progress",
  "/coach",
  "/meal-plans",
  "/premium",
  "/settings",
  "/admin",
];
const SIGNED_OUT_ONLY = ["/login", "/register"];

function hasSession(request: NextRequest): boolean {
  const { cookies } = request;
  return ["ft_session", "__Host-ft_session", "ft_access", "__Host-ft_access"].some((name) =>
    cookies.has(name),
  );
}

/**
 * A fresh nonce per request. Next.js adds it to its own scripts when it sees the policy on the
 * request; `strict-dynamic` then lets those scripts load others (Razorpay Checkout).
 * Styles allow inline because Next.js, Recharts and Motion set style attributes.
 */
function contentSecurityPolicy(nonce: string): string {
  const dev = process.env.NODE_ENV === "development";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' blob: data: https://*.razorpay.com",
    "font-src 'self'",
    "connect-src 'self' https://*.razorpay.com",
    "frame-src https://api.razorpay.com https://checkout.razorpay.com",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(dev ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");
}

function withCsp(request: NextRequest): NextResponse {
  const nonce = btoa(crypto.randomUUID());
  const policy = contentSecurityPolicy(nonce);
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

function matches(pathname: string, prefixes: string[]): boolean {
  return prefixes.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const signedIn = hasSession(request);

  if (!signedIn && matches(pathname, PROTECTED_PREFIXES)) {
    const url = new URL("/login", request.url);
    url.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(url);
  }
  if (signedIn && matches(pathname, SIGNED_OUT_ONLY)) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }
  return withCsp(request);
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|svg|ico|webp)$).*)"],
};
