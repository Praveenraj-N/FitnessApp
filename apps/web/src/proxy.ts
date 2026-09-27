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
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|svg|ico|webp)$).*)"],
};
