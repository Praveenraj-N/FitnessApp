# FitTrack AI — Security Design

FitTrack AI stores health-adjacent personal data: body measurements, photos, diet and weight. This document is the security baseline every phase must meet. Phase 9 includes a full audit against it.

## 1. Threat model (summary)

| Asset | Threats | Primary controls |
|---|---|---|
| Accounts | Credential stuffing, brute force, session theft, account enumeration | Argon2id, rate limits, HttpOnly cookies, refresh rotation with reuse detection, neutral responses |
| Personal and health data | IDOR, data leak via logs, over-broad admin access | `user_id`-scoped repositories, 404 on foreign IDs, log redaction, RBAC + audit |
| Progress photos and scans | Public URL exposure, EXIF GPS leak, malicious files | Private buckets, short-lived presigned URLs, re-encoding, magic-byte validation |
| Payments and entitlements | Forged success callbacks, webhook spoofing, replay | Webhook HMAC over raw body, idempotent events, server-side entitlements |
| AI features | Prompt injection to reach other users' data, cost abuse, unsafe advice | User ID bound outside the model, read-only tools, quotas, safety filter |
| Secrets | Committed keys, leaked env | `.env` ignored, secret scanning in CI, per-environment keys |

## 2. Authentication

| Control | Implementation |
|---|---|
| Password hashing | Argon2id (`pwdlib[argon2]`), library defaults (≥ 19 MiB memory, t=2), with rehash on login when parameters change |
| Password policy | 10–128 characters. Checked against a bundled common-password list. No composition rules (NIST 800-63B). |
| Access token | JWT HS256 signed with `JWT_SECRET` (≥ 32 random bytes), 15 min. Claims: `sub`, `sid`, `role`, `jti`, `iat`, `exp`, `iss`, `aud`. Validation checks the algorithm allow-list, `iss`/`aud`, and that the session is not revoked (the `sid` check is cached briefly). |
| Refresh token | 32 random bytes (`secrets.token_urlsafe`). Stored as SHA-256 in `user_sessions`. 30-day sliding lifetime with a 90-day absolute cap. Rotated on each refresh. Reuse of a rotated token revokes the whole `family_id` and writes an audit event. |
| Cookies | `ft_access` and `ft_refresh` are `HttpOnly; Secure; SameSite=Lax`. The refresh cookie's path is limited to `/api/v1/auth`. The `__Host-` prefix is used in production. |
| Session hint cookie | `ft_session=1` (HttpOnly, no secret) lets the web app's route guard see that a session probably exists. It grants nothing: every API request is authorized from the access token and a server-side session check. |
| CSRF | Double-submit: `ft_csrf` is a readable random cookie that must match the `X-CSRF-Token` header on POST/PUT/PATCH/DELETE. The webhook route is exempt and uses its own signature. |
| Email verification / reset tokens | 32 random bytes, stored hashed, single use, TTL 24 h / 30 min. Issuing a new reset token invalidates earlier ones. A successful reset revokes all sessions and sends a notification email. |
| Enumeration | Register, forgot-password and resend return identical 202 responses with similar timing: a dummy hash is computed when the user doesn't exist. Login returns a generic `INVALID_CREDENTIALS`. |
| Lockout | Progressive delays via rate limiting rather than hard lockouts, which attackers can abuse to lock out legitimate users. Admins are alerted on anomalies. |
| Sensitive operations | Changing email or password, deleting the account and admin role changes require the current password (re-authentication within 10 min). |
| Future | Google OAuth (OIDC with PKCE and state/nonce) and phone OTP (hashed OTP, 5-min TTL, 5 attempts) will reuse the same session layer. |

## 3. Authorization

* **Roles:** `user`, `admin` and `super_admin`. Role changes are made only by a `super_admin` and are audit-logged.
* **Dependencies:** `current_user`, `require_verified_email`, `require_role(Role.ADMIN)` and `require_entitlement("ai_coach")` are FastAPI dependencies applied at the router level. Premium checks are never only in the UI.
* **Ownership:**
  * Every user-data repository method takes `user_id` and filters on it.
  * Access to another user's resource returns 404.
  * There is an automated test per router that attempts cross-user access.
* **Admin UI:** the frontend admin routes are gated for UX, but every `/admin/*` API route enforces the role server-side.

## 4. Input validation and injection

* Pydantic models validate every body, query and path parameter, with strict types, length caps and numeric ranges that mirror the DB `CHECK` constraints.
* SQLAlchemy uses bound parameters everywhere. Raw SQL is used only through `text()` with bind parameters, and is reviewed.
* **XSS:** React escapes by default. `dangerouslySetInnerHTML` is forbidden by an ESLint rule (`react/no-danger`). AI Coach markdown is rendered with a sanitising renderer (no raw HTML). CSP is set as below.
* **Open redirect:** `?next=` redirect targets must be same-site relative paths (`safeNextPath` rejects `//host` and `/\host`).

## 5. File uploads

| Check | Rule |
|---|---|
| Size | 10 MB max for scans and photos (checked on stream, before buffering everything), 2 MB for avatars |
| Type | Magic-byte sniffing: only JPEG, PNG, WebP and HEIC are accepted. The `Content-Type` header and extension are ignored. |
| Decode | Pillow opens the file with a decompression-bomb limit (`MAX_IMAGE_PIXELS`, 40 MP), then re-encodes to JPEG or WebP. This strips EXIF and GPS data and neutralises polyglot files. |
| Naming | Server-generated keys `{kind}/{user_id}/{uuid}.jpg`. User filenames are never used. |
| Storage | Private buckets with no public ACLs. Access is only through presigned GET URLs (5 min for viewing, `Content-Disposition: attachment` for downloads). |
| Serving | Uploaded content is never served from the app origin. |

## 6. Payments

* Checkout success in the browser is **not** trusted. Entitlements change only after a verified webhook.
* The webhook computes HMAC-SHA256 over the **raw request body** with `RAZORPAY_WEBHOOK_SECRET` and compares it in constant time. Invalid signatures get a 400 and are logged.
* **Replay and duplicates:** `payment_events (provider, provider_event_id)` is unique. Already-processed events return 200 without side effects.
* Subscriptions follow an explicit state machine. Illegal transitions are logged and ignored.
* Amounts and plan IDs are validated against the `plans` table, never against values sent by the client.
* Test and live keys are separated per environment. Live keys exist only in production secrets.
* Card data never reaches our servers; Razorpay Checkout handles it, so we stay in PCI SAQ-A scope.

## 7. Transport and headers

Set by the API middleware, by `next.config` headers, and per request by `src/proxy.ts`:

* `Strict-Transport-Security: max-age=63072000; includeSubDomains` (the `preload` directive is left for the owner to add once the domain is final)
* `Content-Security-Policy` (as built, a new nonce per response): `default-src 'self'`; `script-src 'self' 'nonce-…' 'strict-dynamic'` (Razorpay's `checkout.js` loads through `strict-dynamic`); `style-src 'self' 'unsafe-inline'` (Next.js, Recharts and Motion set style attributes); `img-src 'self' blob: data: https://*.razorpay.com`; `connect-src 'self' https://*.razorpay.com`; `frame-src https://api.razorpay.com https://checkout.razorpay.com`; `object-src 'none'`; `base-uri 'self'`; `form-action 'self'`; `frame-ancestors 'none'`; `upgrade-insecure-requests`. Pages therefore render per request. Private images are served through the same origin, so no storage host is listed. An E2E test checks the header and that pages log no CSP violations.
* `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(self), geolocation=()`
* CORS: disabled in production because the app is same-origin via the proxy. In development only `http://localhost:3000` is allowed.
* The API trusts `X-Forwarded-For` only from `FORWARDED_ALLOW_IPS` (the image defaults to `127.0.0.1`). In the Render setup the API is a private service reachable only from the web service, so `*` is safe there.

## 8. Rate limiting and abuse

The `limits` library with a moving window. Each route calls the limiter explicitly, keyed by IP, email or user as appropriate. Production must use shared storage (`RATE_LIMIT_STORAGE_URI=async+redis://…`, e.g. Render Key Value): the API runs 2 processes per instance, and memory counters are per process. Limits are listed in [API.md §3](API.md#3-rate-limits-defaults-configurable). AI features also have daily quotas per user. A `429` response includes `Retry-After`.

## 9. Secrets and configuration

* All secrets come from environment variables (`pydantic-settings`). The app **fails to start** in production if a required secret is missing or is a known placeholder.
* `.env` and `.env.*` are git-ignored, except `.env.example`, which contains placeholders only.
* CI runs `gitleaks` on every PR. Locally the pre-commit hooks block private keys and `.env` files (gitleaks itself isn't installed on the development machine; Phase 9 scanned the tree and full history with equivalent patterns and found nothing).
* Secrets differ per environment and are rotated through the platform secret stores. They are never baked into Docker images (`.dockerignore` excludes `.env*`, keys and local storage); only `NEXT_PUBLIC_*` values, which are public by definition, are build arguments.
* Production refuses to start with a placeholder `JWT_SECRET`, a console email provider, mock payments, local storage or the in-process job queue.

## 10. Logging, audit and monitoring

* Logs are structured JSON (structlog) with `request_id`, `user_id` (when authenticated), route, status and latency.
* **Redaction:** passwords, tokens, cookies, `Authorization` headers, raw webhook payload secrets, image bytes and AI prompt content are never logged.
* **`audit_logs`** is append-only. Application code has no update or delete path for it. It records these actions:
  * `auth.login`, `auth.login_failed`, `auth.logout`
  * `auth.password_changed`, `auth.password_reset`, `auth.email_changed`, `auth.refresh_reuse_detected`
  * `billing.subscription_changed`, `billing.payment_event`
  * `admin.*` (every admin mutation, with before/after in `metadata`)
  * `account.deletion_requested`, `account.restored`, `account.purged`, `account.data_exported`
* Monitored failures are API 5xx, authentication failures, AI provider failures, payment and webhook failures, DB errors and job failures. With `SENTRY_DSN` set, unhandled errors in the API and worker go to Sentry with request bodies, cookies, auth and signature headers and user data stripped (`app/core/observability.py`). Alert thresholds are in [DEPLOYMENT.md](DEPLOYMENT.md#alerts).

## 11. Privacy and data protection

* Explicit consent to process health data is recorded at signup (`users.health_data_consent_at`, alongside `users.terms_accepted_at`). Registration is rejected without both. The consent covers the India DPDP Act 2023 and GDPR-style principles.
* Progress photos are private by default. There is no sharing feature in v1.
* Data export (CSV zip), per-photo deletion and account deletion follow the retention rules in [DATABASE.md §7](DATABASE.md#7-data-retention-and-account-deletion).
* Data is minimised: date of birth rather than age, an optional phone number, and no location data.
* The privacy policy explains the data categories, AI processing by third-party providers and retention periods.

## 12. Dependencies and supply chain

* Lockfiles are committed (`pnpm-lock.yaml`, `uv.lock`). Dependabot (`.github/dependabot.yml`) proposes weekly updates.
* CI runs `pip-audit` and `pnpm audit --prod`. High-severity findings fail the build.
* Dependencies are kept to a small set; every new one needs a stated reason.
* Docker images use slim bases, run as a non-root user (checked in CI) and pin major versions.

## 13. Security testing checklist (per phase)

- [ ] Auth tests: login, bad password, refresh rotation, reuse detection, logout revokes, reset token single use and expiry
- [ ] Authorization tests: cross-user access returns 404 on every resource router; admin routes return 403 for users
- [ ] Premium tests: premium endpoints return 403 `PREMIUM_REQUIRED` for free users, and success for active subscriptions
- [ ] CSRF tests: unsafe requests without the header return 403
- [ ] Upload tests: oversize, wrong magic bytes, decompression bomb, EXIF stripped
- [ ] Webhook tests: bad signature, duplicate event, out-of-order events
- [ ] No secrets in the repo (gitleaks); no stack traces in error responses

## 14. Phase 9 security review (2026-09-29)

| Check | Result |
|---|---|
| Auth: login, bad password, refresh rotation and reuse, logout, reset single use and expiry | ✅ `tests/api/test_auth.py` |
| Authorization: cross-user access is 404 on every resource router | ✅ per-router tests (nutrition, workouts, progress, scans, coach, billing, reports, notifications) |
| Admin routes 401/403 | ✅ `test_admin.py` walks every admin operation in the OpenAPI schema |
| Premium enforced on the server | ✅ `test_billing.py::test_free_accounts_are_refused_premium_features` and per-feature tests |
| CSRF on unsafe requests | ✅ `test_auth.py` |
| Uploads: size, magic bytes, decompression bomb, EXIF stripped | ✅ `test_progress_units.py`, scan tests |
| Webhooks: bad signature, duplicate, out of order, terminal states | ✅ `test_billing.py` |
| Account deletion: password + confirmation, sessions revoked, restore link single use, purge keeps billing, scrubs audit | ✅ `test_account_deletion.py`, `e2e/account-deletion.spec.ts` |
| Security headers and CSP | ✅ `e2e/security-headers.spec.ts` |
| No stack traces in error responses | ✅ `tests/test_errors.py`: an unhandled exception returns the envelope without the exception type, message or traceback |
| Unsafe production settings refused | ✅ `tests/test_config.py` |
| Dependencies | ✅ `pip-audit`: no known vulnerabilities; `pnpm audit --prod`: none (2026-09-29) |
| Secrets | ✅ no keys in the tree or git history; only `.env.example` and `.env.stack.example` (placeholders) are tracked |

Known limits, accepted for launch: `style-src 'unsafe-inline'`; changing email isn't built yet; push notifications aren't built.
