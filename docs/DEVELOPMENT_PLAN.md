# FitTrack AI — Development Plan

Every phase ends with the same **gate**:

1. The phase's tests pass.
2. Lint and type checks are clean (Ruff, mypy, ESLint, tsc).
3. The phase's features are verified manually in the running app.
4. Docs are updated.
5. There is a logical git commit.

A phase is not "done" if any gate item fails.

Priority mapping: **P0** = Phases 1–4, **P1** = Phases 5–6, **P2** = Phases 7–8, **P3** = post-launch.

---

## Phase 0 — Architecture ✅ (this deliverable)

- [x] Repository and environment assessment
- [x] ARCHITECTURE, DATABASE (ERD), API, AI_ARCHITECTURE, SECURITY, DEVELOPMENT_PLAN, ENVIRONMENT
- [x] `.env.example`, `.gitignore`, root README
- [ ] **Decisions needed from the owner before Phase 1** (see the end of this file)

## Phase 1 — Backend foundation (P0) ✅

**Status (2026-09-27):** complete. 61 tests pass (unit + API against real PostgreSQL); Ruff, mypy (strict) and `alembic check` are clean; the full flow was verified live against the dev database and Mailpit.
**Deviations:**
* `change-email` moved to Phase 9 (account settings).
* The rate limiter is the `limits` library, not slowapi, so limits can key on email and user as well as IP.
* Public `/tools/{bmi,bmr,tdee}` endpoints were built early.
* `docker-compose.yml` is provided but not exercised on the dev machine (no Docker).


**Deliverables**
- `git init`, pnpm workspace + uv project skeleton, pre-commit (ruff, gitleaks, prettier)
- `docker-compose.yml`: postgres 17, redis, minio, mailpit (or the native alternative)
- FastAPI app factory, settings (`pydantic-settings`, env-specific), structlog, request-ID, error envelope, security headers, CORS (dev only), health endpoints
- Async SQLAlchemy engine/session, base model + naming convention, Alembic configured
- Migration 001: extensions, enums, `users`, `user_profiles`, `user_sessions`, `auth_tokens`, `goals`, `audit_logs`
- Auth: register, verify email, login, refresh rotation with reuse detection, logout/logout-all, forgot/reset password, change password, CSRF, rate limits
- Email integration: `EmailSender` Protocol, console and Mailpit (SMTP) adapters, Resend adapter, Jinja templates
- Profile: `GET/PUT /users/me/profile`; calculations service (BMI, BMR, TDEE, targets, macros) + `/users/me/metrics` + goals
- Audit logging service

**Tests:** calculation unit tests (known reference values, edge cases, safety floor); auth API tests (all flows, enumeration neutrality, token expiry and reuse, rate limits); authorization tests; migration up/down test.

**Exit:** a user can register, verify, log in, reset their password, create a profile and see BMI/BMR/TDEE/targets, all via the OpenAPI docs.

## Phase 2 — Frontend foundation (P0) ✅

**Status (2026-09-27):**
* **Tests:** 25 Vitest tests and 17 Playwright tests (desktop and mobile) pass. The end-to-end tests cover register → real verification email via Mailpit → login, onboarding, forgot/reset password, route guard, silent token refresh and the unverified banner.
* **Accessibility:** axe (WCAG 2.1 A/AA) finds zero serious or critical violations on 9 public pages and on the signed-in pages in both themes. axe replaced the Lighthouse criterion; it's the engine behind Lighthouse's accessibility audit.
* **Build:** ESLint, `tsc` and the production build (38 routes) are clean.

**Deviations:**
* Next.js 16 renamed `middleware.ts` to `proxy.ts`.
* shadcn/ui now ships on Base UI.
* Unbuilt sections have navigable placeholder pages.
* Pricing reads `src/config/plans.ts`. The prices are placeholders until Phase 7 moves plans to the API.
* The API gained an `ft_session` hint cookie and an admin bootstrap command, `python -m app.cli set-role`.


**Deliverables**
- Next.js App Router + TypeScript strict + Tailwind + shadcn/ui; design tokens (colour, type scale, radius, spacing), light/dark themes
- Rewrite `/api/*` → API; typed API client generated from OpenAPI; TanStack Query provider; error/toast handling; 401 → refresh → retry
- Layouts: marketing, auth, app shell (sidebar desktop / bottom tabs + quick-add mobile), admin shell placeholder
- Auth pages: login, register, verify-email, forgot/reset password (RHF + Zod), `middleware.ts` route gating
- Onboarding flow (profile → goal → target review)
- Dashboard skeleton wired to `/users/me` + metrics; empty/loading/error state components
- Landing page, features, pricing (reads `/billing/plans` with a static fallback in Phase 2), about, contact, privacy, terms; public BMI/TDEE tools

**Tests:** Vitest form-validation tests; Playwright E2E for register → verify (Mailpit API) → login → onboarding, and forgot/reset.

**Exit:** the full auth + onboarding journey works on mobile and desktop widths; no serious/critical axe violations on auth pages.

## Phase 3 — Nutrition (P0) ✅

**Status (2026-09-27):**
* **Food data:** 153 foods from USDA FoodData Central (FNDDS and SR Legacy, public domain), with 423 portions. That includes idli, dosa, sambar, dal, upma, vada, chapati, puri, paratha, naan, biryanis, curries and paneer, plus Indian staples (toor, urad, lobia, besan, jowar, rajgira, sabudana, drumstick, karela, lauki, arbi, chikoo, jamun and more), with Indian household measures (katori, tea cup, glass) as defaults. Provenance is recorded per row (`seeds/data/SOURCES.md`).
* **Tests:** 95 backend tests pass. They cover search (aliases, regional spellings, typos, diet filter), nutrient maths, snapshots, privacy, timezone dates, copy, saved meals, recents, analytics and the seed loader. 20 Playwright tests pass, including a phone test that relogs a recent food in 3 taps from the dashboard and axe scans of the new pages.

**Deviations:**
* INDB (the Indian Nutrient Databank) is not imported. Its repository has no licence and its data derives from IFCT 2017, which is copyrighted, so it's pending an owner decision.
* Rasam, pongal, curd rice, Kerala parotta, chicken 65 and coconut chutney are not in USDA data. Users add them as custom foods.


**Deliverables**
- Migration: food categories, items, servings, logs, saved meals, favourites
- **Seed data:** licence-verified sources only (see decision D3); Indian foods first; seed loader + CSV schema with `source_ref`
- Food search (trigram + aliases, filters), recent/frequent/favourites
- Food diary (by date, meal groups), add/edit/delete, quick-add, copy meal, saved meals
- Daily summary vs goals; dashboard nutrition cards (CalorieRing, MacroProgressBar)
- Frontend: FoodSearch (debounced), serving/quantity sheet with live preview, diary page, saved meals, basic nutrition analytics

**Tests:** nutrient scaling unit tests; diary API tests including timezone day boundaries; E2E "log idli and sambar for breakfast and see totals".

**Exit:** a common food can be logged in ≤ 3 taps from the dashboard; totals match the entries.

## Phase 4 — Workouts (P0) ✅

**Status (2026-09-27):**
* **Seed data:** 57 exercises (including Surya namaskar) with instructions and safety notes; 3, 4, 5 and 6-day weekly templates; 10 achievements.
* **Live logger:**
  * Rows are pre-filled from last time and the suggested progression.
  * Tick to log. A set needs its weight and reps before it can be ticked.
  * An automatic rest timer vibrates, beeps and sends a notification when in the background.
  * A PR badge appears when a set beats an earlier best.
  * A local draft plus retries keep sets through a lost connection, verified by an offline test; leaving the page with unsaved sets triggers a warning.
* **After finishing:** volume, 🏆 records and achievements. There are also history, records, exercise detail with an estimated 1RM trend, and real dashboard data.
* **Tests:** 134 backend tests pass (including your leg-press example: 2,050 kg), plus 23 Playwright tests including a set logged offline.

**Deviations:**
* Plans are weekly (weekday-based) rather than a rotation.
* Workout streaks count weeks that meet the weekly target, since rest days are part of training.
* Sets are drafted in localStorage rather than IndexedDB.
* Achievements arrived in Phase 4 (planned for later).


**Deliverables**
- Migration: muscle groups, exercises, plans/days/exercises, sessions, sets, PRs, streaks, achievements
- Seed exercises (~60) and templates (3/4/5/6-day)
- Exercise library with filters; split builder (templates → customise)
- Today's workout; live SetLogger (auto-filled previous values, previous-session reference, rest timer with notification + vibration, IndexedDB draft, idempotent set upserts, unload warning)
- Session completion: volume, PR detection (weight, reps@weight, est. 1RM, set/session volume), PR toast, streaks, achievements
- History, per-exercise history, PR page, progressive-overload suggestions

**Tests:** volume, 1RM, PR and suggestion unit tests (including the 50×15, 50×15, 55×10 example, which is 2,050 kg; the brief lists 1,850 kg, an arithmetic slip); idempotency tests; E2E "start plan day, log 3 sets, complete, see PR".

**Exit:** the brief's acceptance items for plans, sets, history, comparison, volume and PRs pass.

## Phase 5 — Progress (P1) ✅

**Status (2026-09-27):**
* **Weight:**
  * Weigh-ins in kg or lb.
  * A 7-day trailing-average trend line over neutral daily dots, with a table view.
  * Change over the range and weekly rate. A gentle note appears if loss runs faster than 1% of body weight a week.
  * The newest weigh-in updates the profile weight, so BMI and targets stay current.
* **Measurements:**
  * Body fat, waist, chest, hips, arm, thigh and neck in cm or in, with where-to-measure hints.
  * Partial updates, 30-day changes and a history table.
* **Photos:**
  * Private storage behind an `ObjectStorage` Protocol, with local-disk and S3/MinIO/R2 adapters. The S3 adapter is tested against moto.
  * Upload checks: file content sniffed by magic bytes, a streamed 10 MB cap, a 40 MP bomb guard, and re-encoding to JPEG, which drops EXIF/GPS.
  * The owner-only image endpoint streams the file or redirects to a 5-minute presigned URL.
  * Gallery, side-by-side compare with that day's weight, download and delete.
* **Trends page:** body, training (workouts per week against target, weekly volume, sets per muscle, estimated-1RM small multiples for your top 3 lifts) and 30-day eating averages. Nutrition charts stay on the nutrition trends page.
* **Data export:** a ZIP of CSV files in Settings → Your data. It's rate-limited and audit-logged.
* **Dashboard:** the body card shows the trend weight and weekly change.
* **Tests:** 151 backend tests, 32 Vitest tests and 26 Playwright tests pass. Playwright covers: a weigh-in updates the chart and the dashboard; measurements; a fake image is rejected; a stranger gets 401 on a photo URL; compare, download and delete; export.

**Deviations:**
* Photo URLs are API paths rather than presigned URLs in the list. With S3, the image endpoint redirects to a presigned URL, so links never outlive the session.
* The export is built on request (it's small) rather than as a background job.
* Measurement charts are a table plus 30-day changes. With check-ins every couple of weeks, a line chart per measurement added little.
* Advanced analytics aren't premium-gated yet. Premium arrives in Phase 7.

**Deliverables**
- Measurements (upsert by date), weight chart with 7-day moving average, measurement charts
- Storage integration (`ObjectStorage` Protocol: local disk + S3/MinIO adapters), secure upload pipeline
- Progress photos (front/side/back, gallery, compare, download, delete)
- Analytics pages: nutrition (daily, weekly avg, macro split, protein consistency), workout (frequency, volume, muscle-group volume, strength), body (trends, goal progress)
- Data export (CSV zip)

**Tests:** upload validation tests (see SECURITY §13); chart data endpoints; E2E add weight → chart updates.

## Phase 6 — AI (P1) ✅

**Status (2026-09-28):**
* **Food scan:**
  * Camera or gallery photo → private storage → background analysis → review → confirm to the diary.
  * The model only names foods and portions. The matcher maps labels to the food database (exact name or alias, then trigram similarity; typos like "chiken biryani" work). Nutrition is always database values × grams.
  * Unmatched foods must be resolved before saving. Grams are clamped. Low-confidence items are flagged. There's an "Add oil or ghee" shortcut, and the disclaimer is always shown.
  * Discarding deletes the photo at once; `purge-scans` enforces 30-day retention.
* **FitCoach:**
  * 12 read-only, user-scoped tools (profile, targets, nutrition summary, recent meals, plan, workout and exercise history, records, weight, progress, food and exercise search). Arguments are validated with extra fields forbidden, so a model can't add a `user_id`.
  * Answers stream as they're written, with "Checked: your food log" chips. Conversations are saved; there are at most 6 tool rounds and 60 s per turn.
  * High-risk messages get a supportive reply with Indian helplines and never reach the model.
* **Insights:** 9 deterministic rules on the dashboard (under-eating, weight trend against goal, protein below or on target with diet-aware Indian protein ideas, workout gap, logging gap, strength gains, new records, weekly target met).
* **Quotas and usage:** 30 scans and 60 coach messages a day per user, reset at the user's midnight. Every model call records tokens, estimated cost, latency and errors.
* **Providers:** Claude (`claude-opus-5`) or mock, by env. Mock mode runs the whole pipeline and says so in the UI. The Claude adapters are contract-tested against Messages API-shaped responses replayed through a mock HTTP transport; no live calls in tests.
* **Tests:** 213 backend tests (including 31 safety cases, cross-user tool isolation and replay-exact history), 34 Vitest tests and 28 Playwright tests. Playwright covers scan (mock) → fix unmatched → edit → confirm → diary, and the coach chat with a crisis message. Axe checks now wait for animations to finish (this fixed a flaky toast contrast check).

**Deviations:** see AI_ARCHITECTURE §1 "As built in Phase 6". In short:
* The job queue runs in-process; Redis/ARQ comes with deployment.
* Conversations are capped at 40 questions instead of summarised.
* Macros on scans aren't editable.
* AI access needs a verified email until Premium exists.


**Deliverables**
- Job queue abstraction (in-process dev, ARQ + Redis prod) + worker process
- Food scan: preprocessing, `FoodRecognitionProvider` (mock + Anthropic), matcher, `NutritionProvider` (DB), scan endpoints, review/edit/confirm UI with camera capture
- FitCoach AI: LLM provider (mock + Anthropic), tool registry, agent loop, SSE streaming, safety pre-filter, conversation persistence, chat UI
- Rule-based insights on the dashboard
- AI usage tracking + quotas

**Tests:** see AI_ARCHITECTURE §7; cross-user tool isolation; safety case suite; E2E scan (mock) → edit → confirm → diary.

## Phase 7 — Premium (P2) ✅

**Status (2026-09-28):**
* **Billing:**
  * Tables: `plans` (seeded from `seeds/plans.yaml`, with placeholder prices of ₹199 a month and ₹1,499 a year), `subscriptions`, `payments`, `payment_events` and `invoices` (payment receipts).
  * A `PaymentProvider` Protocol with two adapters: Razorpay over its REST API (contract-tested with a mock transport), and a Razorpay simulator. The simulator signs its own checkout results and webhooks, so the real HMAC checks, parser and state machine run in development and tests.
  * Checkout → verify (moves the subscription to `pending`, with "Activating…" in the UI) → webhook (the only thing that grants Premium) → receipt PDF.
  * Cancel at period end. Daily `reconcile-subscriptions` expires abandoned checkouts and re-checks active subscriptions that are past their period.
* **Entitlements:**
  * Server-side `require_entitlement` guards meal photo scanning, FitCoach, training analytics, nutrition trends beyond 14 days, meal plans and reports.
  * Admins get every feature so they can support users.
  * The UI shows upsells instead of failing.
* **Meal plans:**
  * 5 Indian plans: South Indian vegetarian (free to view), North Indian vegetarian high-protein, eggetarian lighter plate, non-vegetarian muscle gain, and vegan.
  * Built only from database foods and serving labels. Calories are computed by the loader, never typed in; it refuses unknown foods.
  * Follow a plan, swap a food, and log a planned meal to the diary.
* **Reports:** weekly or monthly, as PDF or CSV (nutrition by day against targets, workouts and volume, records, weigh-ins), generated in the background.
* **Pages:** premium page (live prices, test checkout dialog), Settings → Billing (plan, cancel, payments, receipts), meal plans list, detail and today's plan, Progress → Reports. The marketing pricing pages now read `/billing/plans`.
* **Tests:** 229 backend tests pass, including webhook signature, duplicate, out-of-order and terminal-state cases, cancel, halted renewal, reconciliation, and a regression test for a webhook-vs-verify race found by E2E. 34 Vitest tests and 29 Playwright tests pass; Playwright covers the full test-mode purchase, receipt, meal plan logging, report download and cancel.

**Deviations:**
* The free tier is "no active subscription" rather than a `free` row in `plans`.
* Receipts are payment receipts, not GST tax invoices; a tax invoice needs the business's GSTIN and address.
* Premium meal plans can't be previewed without Premium (the free plan shows the format).
* Razorpay checkout in live or test mode hasn't been exercised against Razorpay itself; that needs the owner's Razorpay test keys and plan IDs (manual check in the plan).
* No LLM-phrased weekly summary yet; reports are built only from logged data.


**Deliverables**
- `plans`, `subscriptions`, `payments`, `payment_events`, `invoices` migrations; plan seeds
- `PaymentProvider` Protocol: Razorpay adapter + mock adapter (signs its own test webhooks)
- Checkout, verify, webhook handler (HMAC, idempotency, state machine), reconciliation job, cancel
- Entitlement resolution + `require_entitlement` on scan, coach, advanced analytics, meal plans, reports
- Billing settings page (plan, status, dates, history, cancel); premium page
- Meal plans (seeded from DB foods), follow, substitute, log planned meal
- Premium reports (weekly/monthly PDF/CSV)

**Tests:** webhook signature/duplicate/out-of-order tests; entitlement tests for every premium route; E2E premium purchase with Razorpay test mode (manual) and mock provider (CI).

## Phase 8 — Admin (P2) ✅

**Status (2026-09-28):**
* **Admin API:** role checked on the router; every change audit-logged with before/after values.
  * Metrics overview and daily time series.
  * Users: search, detail with activity counts (not the logs themselves), suspend or reactivate (signs the person out everywhere at once).
  * Roles: `super_admin` only, with password re-entry.
  * Food database: create, edit, hide and verify. Dataset nutrients stay locked. CSV import with a dry run, where any error saves nothing.
  * Exercises, meal-plan publishing and pricing tier, and dashboard announcements (the "content" area).
  * Payments, subscriptions and webhook events, the audit log, and system health.
* **Admin UI:** `/admin` with an overview (stats and a daily chart per metric), users, foods (add, edit, verify, hide, import CSV), exercises, meal plans, announcements, payments (three tabs), audit log (filters and details) and system health (auto-refreshing).
* **Tests:** 240 backend tests pass, including a test that walks every admin operation in the OpenAPI schema and checks 401 without a session and 403 for a normal account, plus audit checks for each kind of change. 30 Playwright tests pass, including an admin journey: promote via CLI, suspend (the member is signed out), add and verify a food, publish an announcement, check the audit log and system health.

**Deviations:**
* "Content" means dashboard announcements.
* Meal plan contents are still edited in the seed file (admins manage publishing and tier).
* Admin foods and exercises can't be deleted, only hidden, because diary entries and workouts point to them.


**Deliverables:** admin shell, metrics overview + time series, user management, food DB management (incl. CSV import and verify), exercises, meal plans, content, payments/subscriptions/events views, audit log viewer, system health.

**Tests:** RBAC tests for every admin route; audit entries written for every mutation.

## Phase 9 — Production (P2) ✅

**Status (2026-09-29):**
* **Account deletion:** password plus typing DELETE, then a 14-day grace period. The account is signed out everywhere, Premium renewal is cancelled at the provider, and a restore link is emailed (logging in during the grace period sends a fresh one). A daily purge deletes the user row so every user-owned table cascades, keeps billing rows unlinked with a name snapshot, removes storage objects and scrubs emails from the audit log (DATABASE.md §7).
* **Notifications:** meal (20:00), workout (18:00, on planned days) and weekly weigh-in reminders in the user's timezone, sent once a day and only when still relevant. Also personal records, achievements, and Premium started or renewal failed. There's a bell with an unread count, a list and mark as read, and Settings → Notifications (in app, email for reminders, time).
* **Jobs:** a Postgres-backed queue and a `python -m app.worker` process with retries, stale-job recovery and a schedule (reminders, reconciliation, purges). `run-job` CLI.
* **Security:** a nonce-based CSP with `strict-dynamic` (all pages render per request), HSTS, production settings guards, a Sentry integration that scrubs data (optional), dependency audits and a secret scan. See SECURITY.md §14.
* **Performance:** EXPLAIN ANALYZE on the hot paths with synthetic volume (all under 1 ms, indexed); charts are loaded only on chart pages.
* **Deployment:** non-root Dockerfiles, a compose `stack` profile, `render.yaml` (private API, worker, Postgres, Key Value), CI audit and image jobs, and Dependabot. DEPLOYMENT.md runbook with alert thresholds; CONTRIBUTING.md; RELEASE_CHECKLIST.md with evidence for every §94 criterion.
* **Tests:** 269 API tests, 34 unit tests and 33 E2E tests pass.

**Deviations:**
* A Postgres queue instead of ARQ + Redis: one fewer service, and plenty for this load. Redis (Render Key Value) is used only for shared rate-limit counters.
* Render for everything instead of Vercel + Render. It keeps the API private, so `X-Forwarded-For` can be trusted for rate limits (DEPLOYMENT.md §7).
* Purged users are deleted rather than anonymised.
* No water, streak or system notification types, and no push.
* Change email is deferred.
* Docker images are built only in CI (there's no Docker on the development machine).
* Live Razorpay and Anthropic calls are still unverified until keys are provided.


**Deliverables**
- Security audit against SECURITY.md; dependency audit; gitleaks clean
- Performance: query review (EXPLAIN on hot paths), N+1 checks, caching, bundle analysis, image optimisation, lazy charts
- Notifications: preferences, reminder dispatcher, in-app bell, email channel
- Account deletion flow + purge job
- Dockerfiles (non-root), full compose, CI (lint, types, tests, build, audit), deployment configs (Vercel + Render/Railway), migrations as release step
- Sentry, alert thresholds, runbook in DEPLOYMENT.md; CONTRIBUTING.md

**Exit:** all acceptance criteria in the brief (§94) are verified and listed with evidence in a release checklist.

---

## Documentation map

| Doc | Created |
|---|---|
| ARCHITECTURE, DATABASE, API, AI_ARCHITECTURE, SECURITY, DEVELOPMENT_PLAN, ENVIRONMENT | Phase 0 |
| README (root, expanded with setup) | Phase 1 |
| CONTRIBUTING | Phase 1 (skeleton) / Phase 9 |
| DEPLOYMENT | Phase 9 |

## Decisions needed before Phase 1

| # | Decision | Recommendation |
|---|---|---|
| D1 | Local infrastructure | **Decided:** portable PostgreSQL 17.10 + Mailpit in `P:\dev-tools`, controlled by `scripts/dev-services.ps1`. Docker was not possible on this machine. |
| D2 | Initialise git in this folder and commit per phase? | **Decided:** yes |
| D3 | Nutrition data sources | **Decided:** start with USDA FDC; add Indian composite dishes only from a licence-checked source |
| D4 | AI provider for vision and coach | **Decided:** Anthropic Claude, mock until a key is added |
