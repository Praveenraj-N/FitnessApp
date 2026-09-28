# FitTrack AI — Architecture

Status: **Phase 0 (design)**. Nothing in this document is implemented yet; it is the target the phases in [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) build toward.

Related: [DATABASE.md](DATABASE.md) · [API.md](API.md) · [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md) · [SECURITY.md](SECURITY.md) · [ENVIRONMENT.md](ENVIRONMENT.md)

---

## 1. Assessment of the starting point

| Item | Finding | Consequence |
|---|---|---|
| Repository | Empty, not a git repo | Greenfield; `git init` at the start of Phase 1 |
| Node.js | v22.15 (LTS), npm 11 | OK for Next.js. pnpm is enabled via `corepack enable` |
| Python | 3.12.10 (also 3.14 via `py`) | Target **3.12** for the API (widest wheel support) |
| uv | 0.11 | Use uv for Python dependency and venv management |
| Docker | **Not installed** | Local Postgres/Redis/MinIO need Docker Desktop *or* native installs — see Risks |
| PostgreSQL | **Not installed** | Blocks Phase 1 until one of the options above is chosen |

## 2. Architectural principles

1. **Modular monolith.** There is one FastAPI service, split internally by domain (auth, profile, nutrition, workouts, progress, ai, billing, admin). It is not split into microservices: the team and the load don't justify that yet. The domain boundaries are kept clean so a hot path such as food scanning can be moved into its own service later.
2. **Backend is the source of truth for rules.** Calculations (BMR, TDEE, volume, PRs, 1RM), entitlements and authorization all live server-side. The frontend renders and validates for UX only.
3. **Providers behind interfaces.** AI, email, storage, payments and job queues are each defined as a Python `Protocol`, with a real adapter and a dev/mock adapter. Adapters are selected by environment variable. Mock output is always labelled as mock (`provider: "mock"` in responses and a visible "Demo mode" badge in the UI).
4. **Canonical metric storage.** The database stores kg, cm, g, ml and kcal. Imperial units are a presentation concern.
5. **Snapshots over references for history.** Food logs copy nutrient values at log time, so editing the food database never rewrites a user's history.
6. **Money as integers.** Amounts are stored in minor units (paise), with an ISO currency code.
7. **Incremental delivery.** Each phase ends with passing tests, lint and type checks, and updated docs.

## 3. System architecture

```mermaid
flowchart LR
    subgraph Client
        B[Browser / mobile web<br/>Next.js app]
    end

    subgraph Vercel["Frontend host (Vercel)"]
        N[Next.js App Router<br/>SSR + RSC + route handlers]
    end

    subgraph API["Backend host (Render / Railway / AWS)"]
        F[FastAPI app<br/>/api/v1]
        W[Worker<br/>Postgres job queue]
    end

    subgraph Data
        PG[(PostgreSQL)]
        R[(Redis / Key Value<br/>rate-limit counters)]
        S3[(S3-compatible storage<br/>private buckets)]
    end

    subgraph External
        AI[Vision / LLM provider]
        PAY[Razorpay]
        EM[Email provider]
        MON[Sentry / log sink]
    end

    B -- HTTPS --> N
    N -- "rewrite /api/* (same-origin cookies)" --> F
    F --> PG
    F --> R
    F -- presigned URLs --> S3
    B -- presigned GET --> S3
    F -- enqueue --> R
    R --> W
    W --> PG
    W --> AI
    W --> S3
    F --> AI
    F --> EM
    PAY -- webhooks --> F
    B -- Checkout JS --> PAY
    F --> MON
    W --> MON
```

**Why the Next.js → FastAPI rewrite:** the browser only ever talks to the web origin, and Next.js proxies `/api/*` to FastAPI. This keeps auth cookies first-party (`SameSite=Lax`, `HttpOnly`, `Secure`). It avoids cross-site cookie problems between `*.vercel.app` and `*.onrender.com`, and it removes the need for CORS in production. Razorpay webhooks go to the API host directly.

**Redis is optional in development.** Without `REDIS_URL`, the job queue runs jobs in-process through FastAPI background tasks, and rate limiting uses in-memory storage. Production requires Redis.

## 4. Technology decisions

| Layer | Choice | Notes |
|---|---|---|
| Web framework | Next.js (latest stable, App Router), React, TypeScript strict | Versions pinned at install time in Phase 2 |
| Styling / UI | Tailwind CSS v4, shadcn/ui (Base UI flavour), Motion (formerly Framer Motion), lucide icons | shadcn components are copied into the repo, so we own them. Forms use native inputs and selects for mobile reliability. |
| Forms | React Hook Form + Zod | Zod schemas mirror API validation for UX |
| Server state | TanStack Query | No global client store; auth state comes from `/users/me` |
| Charts | Recharts | Loaded lazily with `next/dynamic` |
| API client | `openapi-typescript` types generated from FastAPI's OpenAPI (`pnpm gen:api`), plus a thin `openapi-fetch` client | Single typed client; ESLint forbids `fetch('/api/…')` elsewhere, and CI fails if the types drift from the API |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2.0 (async, `asyncpg`), Alembic | |
| Passwords | Argon2id (`argon2-cffi` via `pwdlib`) | |
| Jobs | Postgres queue + `app.worker` (as built; ARQ was planned) | One fewer service, native async, `SKIP LOCKED` claims; hidden behind `JobQueue` (§11) |
| Rate limiting | `limits` (moving window), called explicitly per route so limits can key on IP, email or user | In-memory in dev; Redis storage (`RATE_LIMIT_STORAGE_URI`) is required once more than one API instance runs |
| Images | Pillow (+ `pillow-heif` for iPhone HEIC) | Re-encode uploads and strip EXIF |
| DB | PostgreSQL 17 with the `citext` and `pg_trgm` extensions | Trigram search for foods |
| Storage | S3 API (Cloudflare R2 / AWS S3 / MinIO locally); local-disk adapter for dev | |
| Email | Resend (adapter) with a console/Mailpit adapter for dev | |
| Payments | Razorpay Subscriptions (adapter) | |
| AI | Anthropic Claude (vision + tool use) as the default adapter; model IDs set by env | Swappable per [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md) |
| Testing | pytest + httpx + real Postgres test DB; Vitest + Testing Library; Playwright E2E | No SQLite in tests: the schema relies on Postgres features |
| Lint / types | Ruff, mypy (strict on `app/`); ESLint, `tsc --noEmit`, Prettier | |
| Observability | structlog JSON logs, request IDs, Sentry (optional DSN) | |
| Package managers | pnpm workspaces (JS), uv (Python) | |

## 5. Directory structure

```
fittrack-ai/                      (repo root = P:\Fitness App)
├── apps/
│   ├── web/                      Next.js frontend
│   │   ├── src/
│   │   │   ├── app/
│   │   │   │   ├── (marketing)/  public pages
│   │   │   │   ├── (auth)/       login, register, reset…
│   │   │   │   ├── (app)/        authenticated dashboard shell
│   │   │   │   ├── admin/        admin shell (role-gated)
│   │   │   │   └── layout.tsx
│   │   │   ├── components/
│   │   │   │   ├── ui/           shadcn primitives
│   │   │   │   ├── layout/       AppShell, Sidebar, MobileNav, NotificationBell
│   │   │   │   ├── nutrition/    CalorieRing, MacroProgressBar, FoodSearch, FoodScanner…
│   │   │   │   ├── workout/      WorkoutCard, SetLogger, RestTimer, ExerciseSelector…
│   │   │   │   ├── progress/     WeightChart, ProgressChart, PRCard…
│   │   │   │   ├── coach/        AIChat
│   │   │   │   └── billing/      SubscriptionCard, PlanTable
│   │   │   ├── lib/
│   │   │   │   ├── api/          client.ts, generated schema.d.ts, query keys
│   │   │   │   ├── auth/         session helpers, CSRF header
│   │   │   │   ├── units.ts      metric/imperial conversion
│   │   │   │   └── validation/   Zod schemas
│   │   │   ├── hooks/            useDebounce, useWorkoutDraft, useRestTimer…
│   │   │   └── proxy.ts          route gating (Next 16's replacement for middleware.ts; UX only)
│   │   ├── e2e/                  Playwright end-to-end + axe accessibility tests
│   │   │                         (Vitest tests sit next to the code as *.test.ts)
│   │   └── package.json
│   └── api/                      FastAPI backend
│       ├── app/
│       │   ├── main.py           app factory, middleware, router mount
│       │   ├── api/
│       │   │   ├── deps.py       get_db, current_user, require_role, require_entitlement
│       │   │   └── v1/routes/    auth.py, users.py, nutrition.py, scans.py, workouts.py,
│       │   │                     progress.py, ai.py, meal_plans.py, billing.py,
│       │   │                     webhooks.py, notifications.py, admin/…
│       │   ├── core/             config.py, security.py, logging.py, errors.py, rate_limit.py
│       │   ├── database/         engine/session, base model, mixins
│       │   ├── models/           SQLAlchemy models, one module per domain
│       │   ├── schemas/          Pydantic request/response models per domain
│       │   ├── repositories/     data access (queries only, no business rules)
│       │   ├── services/         business logic per domain (calculations, PR engine…)
│       │   ├── ai/
│       │   │   ├── food_detection/        FoodRecognitionProvider + adapters
│       │   │   ├── food_classification/   label → food_items matching
│       │   │   ├── nutrition_estimation/  NutritionProvider + portion math
│       │   │   ├── coach/                 tool registry, agent loop, safety
│       │   │   └── food_scan_service.py
│       │   ├── integrations/     email/, storage/, payments/, queue/ (Protocols + adapters)
│       │   ├── jobs/             queue (in-process / Postgres), scheduled tasks; worker.py runs them
│       │   ├── middleware/       request id, security headers, CSRF, logging
│       │   └── utils/
│       ├── alembic/              migrations
│       ├── seeds/                seed loaders + data/*.csv (sourced nutrition data)
│       ├── tests/                unit/, integration/, api/
│       └── pyproject.toml
├── packages/
│   └── shared/                   generated OpenAPI TS types, shared enums/constants
├── infrastructure/
│   ├── docker/                   api.Dockerfile, web.Dockerfile
│   └── deploy/                   render.yaml / platform configs
├── scripts/                      gen-api-types, seed, reset-db, dev helpers
├── docs/                         this documentation set
├── .github/workflows/ci.yml
├── docker-compose.yml            postgres, mailpit (+ api, worker, web with --profile stack)
├── .env.example
├── pnpm-workspace.yaml
└── README.md
```

This deviates from the suggested structure in two places:

* `docker/` is merged into `infrastructure/docker/` so all deployment material lives in one tree.
* `integrations/` is added to the backend so that third-party adapters don't leak into `services/`.

## 6. Backend layering

```
route (HTTP, auth deps, schema I/O)
  → service (business rules, transactions, entitlement checks, audit)
    → repository (SQLAlchemy queries)
    → integrations / ai (external providers via Protocols)
```

* Routes contain no business logic and no queries.
* Services receive a `current_user` and never trust IDs from the body for ownership. Every repository query that reads user data is filtered by `user_id`.
* Errors are raised as `AppError(code, message, status)` and rendered by a single handler into the envelope defined in [API.md](API.md). Unexpected exceptions are logged with the request ID and returned as `INTERNAL_ERROR` with no stack trace.

## 7. Authentication architecture (summary)

Full detail is in [SECURITY.md](SECURITY.md#2-authentication).

* **Access token:** a JWT (HS256, 15 min) holding `sub`, `role`, `sid` and `jti`, sent in the `ft_access` cookie (`HttpOnly; Secure; SameSite=Lax; Path=/`).
* **Refresh token:** an opaque 256-bit random value in the `ft_refresh` cookie (`Path=/api/v1/auth`, 30 days). Only its SHA-256 hash is stored, in `user_sessions`. It is **rotated on every use**. Reusing a rotated token revokes the whole session family, which detects token theft.
* **Session hint:** `ft_session` (HttpOnly, `Path=/`, no secret) is set and cleared alongside the session. The refresh cookie is scoped to `/api/v1/auth`, so page requests can't see it; `proxy.ts` uses the hint to route signed-in and signed-out visitors. The API never trusts it, and a failed refresh clears it.
* **CSRF:** a double-submit token. The readable `ft_csrf` cookie must be echoed in the `X-CSRF-Token` header on unsafe methods. Combined with SameSite=Lax this covers the proxy setup.
* **Email verification and password reset:** single-use random tokens, stored hashed in `auth_tokens` with an expiry (verify: 24 h, reset: 30 min). Using a token marks it used. A password reset revokes all sessions.
* **Anti-enumeration:** `forgot-password` and `register` return the same response whether or not the email exists. Registering an existing email sends that address a "you already have an account" email instead of an error.

```mermaid
sequenceDiagram
    autonumber
    participant U as Browser
    participant N as Next.js (proxy)
    participant A as FastAPI
    participant DB as Postgres
    participant E as Email

    U->>N: POST /api/v1/auth/register
    N->>A: forward
    A->>DB: create user (argon2id hash), auth_token(email_verify, hashed)
    A->>E: send verification link (raw token)
    A-->>U: 202 "Check your email"
    U->>N: GET /verify-email?token=…
    N->>A: POST /auth/verify-email {token}
    A->>DB: find by sha256(token), unused & unexpired → mark used, set email_verified_at
    U->>N: POST /api/v1/auth/login
    N->>A: forward
    A->>DB: verify hash, create user_session (refresh hash), audit_log(login)
    A-->>U: Set-Cookie ft_access, ft_refresh, ft_csrf
    Note over U,A: access token expires after 15 min
    U->>N: POST /api/v1/auth/refresh (ft_refresh cookie)
    N->>A: forward
    A->>DB: rotate refresh (old marked rotated; reuse ⇒ revoke family)
    A-->>U: new cookies
```

Unverified users can log in and complete onboarding, but AI features, payments and email change require a verified email. This keeps first-use friction low.

## 8. Domain calculations (server-side, unit-tested)

These are **estimates** and are labelled as such in the UI.

| Metric | Formula |
|---|---|
| BMI | `kg / m²`. Categories: <18.5 underweight, 18.5–24.9 normal, 25–29.9 overweight, ≥30 obese. Shown with a note that BMI ignores muscle mass and body composition. An Asian-population cut-off note (≥23 overweight) is shown when relevant. |
| BMR (Mifflin-St Jeor) | `10·kg + 6.25·cm − 5·age + s`, with `s = +5` (male) or `−161` (female). Profiles store `sex_for_calculation` separately from gender identity. For "prefer not to say", the average of the two constants is used and the result is flagged as a less precise estimate. |
| TDEE | `BMR × factor`: sedentary 1.2, light 1.375, moderate 1.55, very 1.725, extreme 1.9 |
| Calorie target | Weight loss: TDEE × 0.80. Muscle gain: TDEE × 1.10. Maintenance and general fitness: TDEE. **Safety floor:** never below max(BMR, 1200 kcal); below that, the user sees a warning and a "consult a professional" note. Users can override the target, and the override is stored with `source=manual`. |
| Macros | Protein g/kg: loss 1.8, gain 1.8, maintenance/general 1.4. Fat is 25 % of kcal. Carbs take the remaining kcal. |
| Set volume | `weight_kg × reps`; session and exercise volume are sums over working sets (warm-ups excluded) |
| Estimated 1RM | Epley `w × (1 + reps/30)`. Only computed for reps ≤ 12, and labelled "estimated". |

**Progressive-overload suggestion.** Each exercise uses a double-progression rule with a rep range from the plan (default 8–12):

* If every working set in the last session reached the top of the range, and the average RPE was ≤ 8 (or unknown), suggest adding the smallest weight step: +2.5 kg for upper body or isolation exercises, +5 kg for lower-body compounds, configurable.
* If the sets were within the range but not at the top, suggest repeating the weight and aiming for one more rep.
* If reps fell below the bottom of the range in two consecutive sessions, suggest keeping or reducing the weight.

The output is always phrased as "Suggested progression".

**PR detection** runs when a session is completed. It checks the max weight for the exercise, the max reps at a given weight, the best estimated 1RM, the best set volume and the best session volume. It writes `personal_records` rows and emits a notification.

## 9. Frontend route structure

| Group | Routes |
|---|---|
| Marketing (public, static/ISR) | `/`, `/features`, `/pricing`, `/about`, `/contact`, `/privacy`, `/terms` |
| Auth (public, redirect if logged in) | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` |
| Onboarding | `/onboarding` (profile → goal → target review) |
| App shell (authenticated) | `/dashboard` |
| Nutrition | `/nutrition` (food diary, `?date=`), `/nutrition/add`, `/nutrition/scan`, `/nutrition/meals` (saved meals), `/nutrition/analytics` |
| Workout | `/workouts/today`, `/workouts/session/[id]` (live logger), `/workouts/plans`, `/workouts/plans/[id]`, `/workouts/exercises`, `/workouts/exercises/[slug]`, `/workouts/history`, `/workouts/records` |
| Progress | `/progress/weight`, `/progress/measurements`, `/progress/photos`, `/progress/analytics` |
| AI | `/coach`, `/coach/[conversationId]` |
| Meal plans | `/meal-plans`, `/meal-plans/[slug]` |
| Premium | `/premium` (plans + checkout), `/settings/billing` |
| Settings | `/settings/profile`, `/settings/goals`, `/settings/account` (email, password, delete), `/settings/notifications`, `/settings/privacy` (export, data deletion), `/settings/billing` |
| Tools (public + in-app) | `/tools/bmi`, `/tools/tdee` (public calculators are a marketing entry point) |
| Admin (role `admin`) | `/admin`, `/admin/users`, `/admin/users/[id]`, `/admin/foods`, `/admin/exercises`, `/admin/meal-plans`, `/admin/content`, `/admin/payments`, `/admin/audit-logs`, `/admin/system` |

**Navigation.**

* Desktop: a collapsible sidebar with the section groups from the brief.
* Mobile: a bottom tab bar (Home · Food · Workout · Progress · Coach) with a centre **+** button that opens a quick-add sheet (Search · Scan · Recent · Start workout).

## 10. Key data flows

### Workout logging (resilient to poor connectivity)

```mermaid
sequenceDiagram
    participant UI as SetLogger (browser)
    participant LS as IndexedDB draft
    participant A as API
    UI->>A: POST /workouts/sessions {client_id, plan_day_id}
    A-->>UI: session (status=in_progress) + previous-session reference & suggestions
    loop each set
        UI->>LS: save draft set (client-generated set id)
        UI->>A: PUT /workouts/sessions/{id}/sets/{set_id} (idempotent upsert)
        alt network error
            UI->>LS: mark pending; retry with backoff
        end
        UI->>UI: start rest timer
    end
    UI->>A: POST /workouts/sessions/{id}/complete
    A->>A: compute volume, detect PRs, update streaks/achievements
    A-->>UI: summary + new PRs
    UI->>LS: clear draft
```

Sets are upserted by client-generated UUIDs, so retries never create duplicates. A `beforeunload` warning fires while sets are pending. We do not claim full offline support; this is draft persistence with retry.

### Food logging

`+ Add Food → search (debounced, trigram) / recent / favourites → pick serving + quantity → live nutrient preview → Log`. That is three taps for a recent food. "Repeat yesterday's breakfast" copies the rows as new logs. The scan flow is described in [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md).

### Subscription and payment

```mermaid
sequenceDiagram
    autonumber
    participant U as Browser
    participant A as FastAPI
    participant RZ as Razorpay
    participant DB as Postgres

    U->>A: POST /billing/checkout {plan_code}
    A->>RZ: create subscription (plan_id, customer notes: user_id)
    A->>DB: subscriptions(status=created, provider_subscription_id)
    A-->>U: {key_id, subscription_id}
    U->>RZ: Razorpay Checkout (card/UPI mandate)
    RZ-->>U: handler(payment_id, subscription_id, signature)
    U->>A: POST /billing/verify {…signature}
    A->>A: verify HMAC(payment_id|subscription_id, key_secret)
    A->>DB: subscription status=pending_webhook (UI shows "Activating…")
    RZ->>A: POST /webhooks/razorpay (X-Razorpay-Signature)
    A->>A: verify HMAC(raw body, webhook_secret)
    A->>DB: insert payment_events (unique provider_event_id) — duplicate ⇒ 200 no-op
    A->>DB: subscription.activated / subscription.charged ⇒ status=active, period dates, payments row, invoice
    A->>DB: audit_log(subscription_change)
    U->>A: GET /billing/subscription (poll) ⇒ active
```

* **Only a verified webhook grants entitlements.** The checkout handler's signature check only moves the UI into an "activating" state.
* Webhooks may arrive out of order. The handler therefore applies state transitions by comparing the provider's event timestamp and entity status. Duplicates are dropped by the unique constraint on `provider_event_id`.
* A daily reconciliation job fetches the provider state for subscriptions that have been in `created` or `pending` for more than 24 h.
* Entitlements are resolved server-side from the active subscription's plan features. Routes are protected with `Depends(require_entitlement("ai_food_scan"))`. The UI reads `/users/me/entitlements` only to decide what to show.
* **Plan configuration** (price, currency, interval, provider plan ID, feature list) lives in the `plans` table, seeded from `seeds/plans.yaml`, and is served by `GET /billing/plans`. The pricing page and the premium page both read it, so prices are never hard-coded.

## 11. Background jobs

**As built (Phase 9):** a `JobQueue` Protocol with two implementations. `in_process` (development and tests) runs jobs as asyncio tasks in the API. `postgres` (required in production) stores each job as a row in `jobs`; `python -m app.worker` claims rows with `SELECT … FOR UPDATE SKIP LOCKED`, retries failures with exponential backoff (3 attempts), re-queues jobs from a worker that died, and runs the schedule below. This replaces the planned ARQ + Redis: it removes a service from production, jobs are backed up and restored with the rest of the data, and the load (a few jobs per user per day) is far below what a Postgres queue handles. Any number of workers can run; each schedule slot is enqueued once through a unique `dedupe_key`.

| Job | Trigger | Notes |
|---|---|---|
| `process_food_scan` | scan upload | Vision call, DB matching, writes `food_scan_items` |
| `generate_report` | premium request | Report PDF/CSV written to storage |
| `deliver_mock_webhook` | mock checkout (dev/test only) | Delivers the simulator's signed webhooks |
| `send_reminders` | every 15 min | Meal, workout and weekly weigh-in reminders in each user's timezone; once a day per type, inside a 3-hour window, only if still relevant |
| `reconcile_subscriptions` | every 6 h | Handles missed webhooks and abandoned checkouts |
| `purge_accounts` | daily | Deletes accounts past the 14-day grace period (DATABASE.md §7) |
| `purge_scans` | daily | Scan images past `SCAN_RETENTION_DAYS` |
| `purge_notifications` | daily | Read notifications older than 90 days |
| `purge_finished_jobs` | daily | Done jobs after 7 days, failed after 30 |

Emails are still sent in-request as FastAPI background tasks (auth) or from the job that produced them (reminders, purge). Achievements and records are evaluated in the request that completes the workout, and create notifications in the same transaction.

## 12. Deployment architecture

**As built (Phase 9):** everything runs on Render from `render.yaml`; see [DEPLOYMENT.md](DEPLOYMENT.md).

```mermaid
flowchart TB
    U[Users] --> WEB[Next.js web service<br/>public, CSP + HSTS]
    WEB -->|/api/v1 rewrite, private network| APISVC[FastAPI private service]
    RZ[Razorpay] -->|webhooks via /api/v1| WEB
    APISVC --> PGM[(Managed Postgres 17)]
    WK[Worker<br/>python -m app.worker] --> PGM
    APISVC --> KV[(Key Value<br/>rate-limit counters)]
    APISVC --> OBJ[(S3 / R2 private bucket)]
    WK --> OBJ
    APISVC -.-> SEN[Sentry, optional]
    WK -.-> SEN
```

The API is private, so only the web service can reach it and set `X-Forwarded-For`. Migrations run as Render's pre-deploy step (`alembic upgrade head`) before the new version takes traffic. Vercel for the web app is possible but not the default: the API would have to be public, and the client IP used for rate limiting could then be spoofed (DEPLOYMENT.md explains).

## 13. External services (eventually required)

| Service | Purpose | Needed by | Dev fallback |
|---|---|---|---|
| PostgreSQL (Neon / Supabase / RDS / Render) | Primary DB | Phase 1 | Docker or native install |
| Email (Resend / SendGrid / SES) | Verification, reset, reminders | Phase 1 | Console adapter / Mailpit |
| S3-compatible storage (R2 / S3) | Scans, progress photos, avatars, reports | Phase 5 | Local-disk adapter / MinIO |
| Redis / Render Key Value | Shared rate-limit counters (the queue uses Postgres) | Phase 9 (prod) | In-memory limiter |
| AI provider (Anthropic) | Food vision, AI Coach | Phase 6 | Mock provider (labelled) |
| Razorpay | Subscriptions, payments | Phase 7 | Mock provider + signed test webhook fixtures |
| Sentry (optional) | Error monitoring for API and worker; headers, bodies and user data are scrubbed | Phase 9 | Disabled when `SENTRY_DSN` is empty |
| Nutrition data sources | Seed food DB (IFCT 2017, INDB, USDA FoodData Central) | Phase 3 | — (see risk R3) |

## 14. Technical risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | Dev machine can't run Docker: virtualization is disabled in the BIOS, there is no WSL, no admin rights, and 8 GB RAM | Local stack differs from prod containers | **Resolved:** portable PostgreSQL 17.10 and Mailpit are installed in `P:\dev-tools` and started with `scripts/dev-services.ps1`. Redis and storage use the in-process and local-disk fallbacks. Docker files are still written for CI and deployment, and CI runs them. |
| R2 | Food-scan accuracy on Indian mixed dishes (thalis, curries, hidden oil/ghee) and portion estimation from 2D images | Poor estimates erode trust | Nutrition comes from the DB, never from the model. The model's confidence is shown, the user must confirm, and "estimate" wording is used throughout. Corrections are logged to improve matching later. |
| R3 | **Nutrition data provenance and licensing.** IFCT 2017 (NIN) is copyrighted; INDB and USDA FDC have different terms. | Legal exposure, fabricated values | Every `food_items` row has `source` and `source_ref`. Seed only from sources whose licence we have verified; USDA FDC is public domain. Never hand-invent values. Unverified rows are flagged `verified=false`. |
| R4 | AI cost and latency | Margins, UX | Scans run on a queue with a progress UI; images are downscaled to ≤1568 px; per-user daily quotas; coach context is trimmed; token usage is logged in `ai_usage_events`. |
| R5 | Webhook ordering, duplicates and missed deliveries | Wrong entitlement state | Unique event IDs, state-machine transitions, daily reconciliation, audit trail |
| R6 | Timezones and the "day" boundary for diaries and streaks | Logs on the wrong day, broken streaks | `log_date` is a local date computed from the profile timezone; streaks are computed in the user's timezone; timestamps are stored in UTC |
| R7 | Health-data privacy (India DPDP Act 2023, GDPR if EU users) | Regulatory | Explicit consent at signup, private-by-default photos, export and deletion, a documented retention policy, data minimisation |
| R8 | Eating-disorder and medical-advice safety in the AI Coach and calorie targets | User harm | Calorie floors, a safety system prompt, a pre-filter for high-risk topics with supportive templated replies, disclaimers, no diagnosis |
| R9 | Cross-origin auth between the Vercel and API hosts | Broken sessions | The same-origin proxy described in §3 |
| R10 | Scope size (99 requirements) | Never shipping | Strict phase gates with P0 first; P2/P3 features are deferred without apology |
| R11 | Offline set logging conflicts | Duplicate or lost sets | Client UUIDs, idempotent upserts, server wins on conflict with a warning |
