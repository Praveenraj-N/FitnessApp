import type { NextConfig } from "next";

const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Camera is needed on this origin for the food scanner (Phase 6).
  { key: "Permissions-Policy", value: "camera=(self), microphone=(), geolocation=()" },
  // A nonce-based Content-Security-Policy is added with the Phase 9 security pass.
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // The browser only ever talks to this origin; /api/v1/* is proxied to FastAPI so auth cookies
  // are first-party (docs/ARCHITECTURE.md §3).
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${apiUrl}/api/v1/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;
