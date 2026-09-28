# FitTrack AI — API Design

REST over JSON, versioned under `/api/v1`. FastAPI serves the OpenAPI spec at `/api/v1/openapi.json`, with interactive docs at `/api/docs` in non-production environments. TypeScript types for the frontend are generated from that spec (`scripts/gen-api-types`).

## 1. Conventions

**Success envelope**

```json
{ "success": true, "data": { … }, "meta": { "next_cursor": "…" } }
```

**Error envelope.** Stack traces are never returned. Technical details are logged with the `request_id`.

```json
{
  "success": false,
  "error": {
    "code": "INVALID_FOOD_ENTRY",
    "message": "Unable to process this food entry.",
    "details": [{ "field": "quantity", "issue": "must be greater than 0" }],
    "request_id": "01J…"
  }
}
```

| HTTP | Typical codes |
|---|---|
| 400 | `VALIDATION_ERROR`, `INVALID_FOOD_ENTRY`, `INVALID_FILE` |
| 401 | `UNAUTHENTICATED`, `TOKEN_EXPIRED`, `INVALID_CREDENTIALS` |
| 403 | `FORBIDDEN`, `CSRF_FAILED`, `EMAIL_NOT_VERIFIED`, `PREMIUM_REQUIRED` |
| 404 | `NOT_FOUND`. This is also returned for other users' resources, so their existence is not leaked. |
| 409 | `CONFLICT`, `ALREADY_EXISTS` |
| 413 | `FILE_TOO_LARGE` |
| 422 | Pydantic validation failures, normalised to `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` (with a `Retry-After` header), `AI_QUOTA_EXCEEDED` |
| 5xx | `INTERNAL_ERROR`, `PROVIDER_UNAVAILABLE` |

**Other conventions**

* **Pagination:** cursor-based for time-ordered user data (`?limit=&cursor=`); offset-based for admin tables (`?page=&page_size=`). The maximum `limit` is 100.
* **Dates:** `YYYY-MM-DD` means a user-local date. Timestamps are ISO-8601 UTC.
* **Units:** request and response bodies are always metric. Unit conversion is done in the client.
* **Auth:** cookies (see SECURITY.md). Unsafe methods also require the `X-CSRF-Token` header.
* **Idempotency:** workout sessions and sets use client-generated IDs. `POST /billing/checkout` accepts an `Idempotency-Key` header.
* **Legend:** 🔓 public · 🔐 authenticated · ✉️ verified email required · ⭐ premium entitlement · 🛡️ admin

## 2. Endpoints

### Auth — `/auth`
| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/auth/register` | 🔓 | `{email, password, name, accept_terms: true, health_data_consent: true}`. Always returns 202 with a neutral message. |
| POST | `/auth/login` | 🔓 | Sets session cookies. Rate limited per IP and per email. |
| POST | `/auth/logout` | 🔐 | Revokes the current session |
| POST | `/auth/logout-all` | 🔐 | Revokes all sessions |
| POST | `/auth/refresh` | cookie | Rotates the refresh token |
| POST | `/auth/verify-email` | 🔓 | `{token}` |
| POST | `/auth/resend-verification` | 🔐 | Rate limited |
| POST | `/auth/forgot-password` | 🔓 | Always returns 202 |
| POST | `/auth/reset-password` | 🔓 | `{token, new_password}`; revokes all sessions |
| POST | `/auth/change-password` | 🔐 | `{current_password, new_password}` |
| POST | `/auth/change-email` | 🔐✉️ | Sends confirmation to the new address. *Not built yet (deferred after Phase 9); to change an email today, contact support.* |
| POST | `/auth/restore-account` | 🔓 | `{token}` from the deletion email. Cancels a pending deletion; then log in as usual. 30 per hour per IP. |
| GET | `/auth/csrf` | 🔓 | Issues the `ft_csrf` cookie. Clients call this once before any unsafe request. |

### Users and profile — `/users`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/users/me` | 🔐 | User, profile, current goal, role |
| PATCH | `/users/me` | 🔐 | Name, phone |
| GET/PUT | `/users/me/profile` | 🔐 | Fitness profile (onboarding) |
| GET | `/users/me/entitlements` | 🔐 | Resolved plan features, for the UI only |
| GET | `/users/me/metrics` | 🔐 | BMI, BMR, TDEE and suggested targets with explanations |
| GET | `/users/me/goals` | 🔐 | Goal history |
| POST | `/users/me/goals` | 🔐 | New goal with `effective_from`, either calculated or manual |
| GET | `/users/me/sessions` | 🔐 | Active devices. `id` is the session ID, `current` marks this device, `last_active_at` is the last token refresh. |
| DELETE | `/users/me/sessions/{id}` | 🔐 | Revoke a device |
| GET | `/users/me/export` | 🔐 | A ZIP of CSV files (profile, targets, food log, workout sets, measurements, records, photo list) with a README. Built on request; 5 per hour; audit-logged. |
| DELETE | `/users/me` | 🔐 | `{password, confirmation: "DELETE"}` starts the 14-day deletion grace period: signs out everywhere, stops Premium renewal at the provider (503 `PAYMENTS_UNAVAILABLE` and nothing changes if that fails), emails a restore link, returns `{delete_on}`. 409 `SUPER_ADMIN_DELETION` for a super admin. While pending, login with the right password returns 403 `ACCOUNT_PENDING_DELETION` and emails a fresh restore link. Retention: DATABASE.md §7. |

### Calculators — `/tools` (public)
| POST | `/tools/bmi`, `/tools/bmr`, `/tools/tdee` | 🔓 | Stateless calculators for the marketing pages. Rate limited. |
|---|---|---|---|

### Nutrition — `/nutrition`
Foods hold nutrients **per 100 g**. Diary entries store a snapshot of the nutrients at log time.

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/nutrition/foods?q=&category=&diet=&min_protein=&max_calories=&limit=&offset=` | 🔐 | Search by name or alias with typo tolerance (pg_trgm). Exact name or alias matches rank first. `diet` takes the profile preference (`vegetarian`, `eggetarian`, `vegan`). Results include servings and an `is_favorite` flag. |
| GET | `/nutrition/foods/{id}` | 🔐 | Detail; another user's custom food returns 404 |
| POST | `/nutrition/foods` | 🔐 | Private custom food, entered per serving and stored per 100 g |
| DELETE | `/nutrition/foods/{id}` | 🔐 | Hides your own custom food. Diary snapshots are kept. |
| GET | `/nutrition/foods/recent`, `/nutrition/foods/frequent` | 🔐 | Each food with the last portion used, for one-tap relogging |
| GET | `/nutrition/foods/favorites` · PUT/DELETE `/nutrition/foods/{id}/favorite` | 🔐 | |
| GET | `/nutrition/categories` | 🔐 | |
| GET | `/nutrition/diary?date=` | 🔐 | Entries grouped by breakfast, lunch, dinner and snacks, with totals (including fibre, sugar and sodium), targets for that date and the logging streak |
| POST | `/nutrition/logs` | 🔐 | `{food_id, serving_id?, quantity, meal_type, meal_label?, log_date}`. Without `serving_id`, `quantity` is grams. The server computes nutrients. Dates are limited to 2 years back and 7 days ahead in the user's timezone. |
| POST | `/nutrition/logs/quick-add` | 🔐 | Calories, with optional macros, without a food |
| PATCH/DELETE | `/nutrition/logs/{id}` | 🔐 | Change the portion, meal or date, or delete |
| POST | `/nutrition/logs/copy` | 🔐 | `{from_date, to_date, meal_type?, to_meal_type?}` ("repeat yesterday's breakfast") |
| GET/POST | `/nutrition/saved-meals` · POST `/nutrition/saved-meals/from-diary` · DELETE `/nutrition/saved-meals/{id}` | 🔐 | Reusable meals, created manually or from a logged meal |
| POST | `/nutrition/saved-meals/{id}/log` | 🔐 | `{meal_type, log_date}` logs every item, using current food values |
| GET | `/nutrition/analytics?start=&end=` | 🔐 | Daily totals against targets, averages over logged days, protein and calorie target hit counts, and macro split. Up to 92 days. Premium-only analytics come in Phase 7. |

### Food scan — `/nutrition/scans`
✨ = verified email (and Premium, once `AI_REQUIRE_PREMIUM` is on in Phase 7).

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/nutrition/scans` | 🔐✨ | multipart `file`. Checked like progress photos (magic bytes, 10 MB, 40 MP), re-encoded (EXIF/GPS stripped, 1568 px) and stored privately. Returns `202` with the scan (`status: "pending"`); analysis runs as a background job. Daily quota (`QUOTA_EXCEEDED` 429), 10 per minute. |
| GET | `/nutrition/scans` · `/nutrition/scans/{id}` | 🔐 | Poll until `status` is `completed` or `failed`. Items carry the detected label, confidence (`low_confidence` below 0.5), household measure, the matched food and editable grams with nutrition from the food database, or `food: null` with `suggestions` when nothing matched. Includes `disclaimer`, `hidden_fat_note`, `is_demo`, `unresolved_count` and, on failure, `error_code` + `error_message` (`NOT_FOOD`, `PROVIDER_UNAVAILABLE`, `AI_PARSE_ERROR`, `AI_REFUSED`, `INTERNAL_ERROR`). |
| GET | `/nutrition/scans/{id}/image` | 🔐 | The owner's photo, `Cache-Control: private` |
| PATCH | `/nutrition/scans/{id}/items/{item_id}` | 🔐 | `{food_id?, grams?}`. Nutrition is recalculated from the database; macros can't be typed in. |
| POST | `/nutrition/scans/{id}/items` | 🔐 | `{food_id, grams}`: add a missed food (oil, ghee, a side) |
| DELETE | `/nutrition/scans/{id}/items/{item_id}` | 🔐 | Remove an item |
| POST | `/nutrition/scans/{id}/confirm` | 🔐 | `{meal_type, log_date}`. Refused while any item is unmatched (`SCAN_UNRESOLVED` 422). Writes one `food_logs` row per item (`source: "scan"`); the scan can't be edited afterwards (409). |
| DELETE | `/nutrition/scans/{id}` | 🔐 | Discard: the photo is deleted immediately. Not allowed once confirmed. |

### Workouts — `/workouts`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/workouts/exercises?q=&muscle=&equipment=&difficulty=` | 🔐 | Library search (typo-tolerant, aliases such as "military press" or "surya namaskar") |
| GET | `/workouts/exercises/{slug}` · `/workouts/exercises/{slug}/history` | 🔐 | Instructions and safety notes; your sessions with volume, best set and estimated 1RM; current records |
| POST | `/workouts/exercises` | 🔐 | Private custom exercise |
| GET | `/workouts/muscle-groups` · `/workouts/templates` | 🔐 | Reference data; 3, 4, 5 and 6-day weekly templates |
| GET/POST | `/workouts/plans` | 🔐 | Your plans; create an empty plan or copy a template (`template_id`) |
| GET/PATCH/DELETE | `/workouts/plans/{id}` · POST `/workouts/plans/{id}/activate` | 🔐 | One active plan at a time |
| PUT | `/workouts/plans/{id}/days/{weekday}` | 🔐 | Replace a day (0 = Monday): name, rest flag, exercises with sets, rep range and rest |
| GET | `/workouts/today` | 🔐 | Today's plan day with a suggested progression per exercise, any workout in progress, this week's count and streak, recent records |
| POST | `/workouts/sessions` | 🔐 | Start `{client_id, plan_day_id?, name?}`. The same `client_id` returns the same session (200). A second workout while one is in progress returns 409 `ACTIVE_SESSION_EXISTS` with its id. |
| GET | `/workouts/sessions/active` · `/workouts/sessions/{id}` | 🔐 | Per exercise: plan target, last time's sets, suggestion, logged sets; records set (when completed) |
| PATCH | `/workouts/sessions/{id}` | 🔐 | Name, notes, exercise order; exercises with logged sets can't be removed (409) |
| PUT | `/workouts/sessions/{id}/sets/{set_id}` | 🔐 | Idempotent upsert; `set_id` is generated by the client. Validated per tracking type. Returns `beats`: records this set would beat. |
| DELETE | `/workouts/sessions/{id}/sets/{set_id}` · `/workouts/sessions/{id}` | 🔐 | Remove a set; discard or delete a workout (its records go with it) |
| POST | `/workouts/sessions/{id}/complete` | 🔐 | Totals volume (working sets), records new bests (first-time values are baselines, not records), unlocks achievements |
| GET | `/workouts/history?exercise_id=&muscle=&limit=&offset=` · `/workouts/records` | 🔐 | Finished workouts; current bests per exercise and the records timeline |
| GET | `/workouts/analytics?weeks=` | 🔐 | `weeks` 4–52. Per week (Monday start): workouts, working sets, volume. Working sets per primary muscle, estimated-1RM trend for your 3 most-trained lifts, weeks that met the target (current week excluded). |
| GET | `/achievements` | 🔐 | All achievements with progress and unlock dates |

### Progress — `/progress`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/progress/measurements?start=&end=` | 🔐 | All check-ins, oldest first. Metric units. |
| PUT | `/progress/measurements/{date}` | 🔐 | Upsert by date. Only the fields sent change; `null` clears one; an entry can't end up empty (422). Dates can't be in the future or more than 10 years back (422 `INVALID_DATE`). A weigh-in that is the newest one also updates the profile weight, so BMI and targets stay current. |
| DELETE | `/progress/measurements/{date}` | 🔐 | Deletes the whole day's entry |
| GET | `/progress/weight?days=` | 🔐 | `days` 7–730. Weigh-ins with a 7-day trailing-average `trend_kg`; latest, trend, change over the range, weekly rate (least-squares slope of the trend over 28 days; null until 7 days of data), goal type and target weight |
| GET | `/progress/summary` | 🔐 | 90-day weight series, latest value and 30-day change per body measurement, photo and entry counts |
| POST | `/progress/photos` | 🔐 | multipart `file`, `pose` (front/side/back), `taken_on`. Max 10 MB (413 `FILE_TOO_LARGE`, checked while streaming). Type is detected from the file's bytes (JPEG, PNG, WebP, HEIC), not the name or header (400 `INVALID_FILE`). Images over 40 MP are refused. Re-encoded to JPEG (2048 px max plus a 480 px thumbnail), which strips EXIF/GPS. 30 per hour. |
| GET | `/progress/photos` | 🔐 | Your photos, newest first, with API paths for the image, thumbnail and download |
| GET | `/progress/photos/{id}/image?size=full\|thumb&download=` | 🔐 | Owner only (404 for anyone else). Local storage streams the bytes with `Cache-Control: private`; S3 answers 307 to a 5-minute presigned URL. `download=true` sets an attachment filename. |
| DELETE | `/progress/photos/{id}` | 🔐 | Deletes the row, then the stored image and thumbnail |

### Dashboard and gamification
| GET | `/dashboard?date=` | 🔐 | One aggregated call: targets, totals, today's meals and workout, weight trend, streaks, recent PRs, insights |
|---|---|---|---|

### AI Coach — `/ai`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/ai/status` | 🔐 | Active providers (`mock` = demo mode), whether email verification is needed, and today's remaining scan and coach quota |
| GET | `/ai/conversations` · POST `/ai/conversations` | 🔐 · 🔐✨ | List (newest first) or start a conversation |
| GET/DELETE | `/ai/conversations/{id}` | 🔐 | Visible messages (`role`, `text`, `tools_used` labels such as "your food log", `safety`), or delete |
| POST | `/ai/conversations/{id}/messages` | 🔐✨ | `{text}` (1 to 2,000 chars). Streams `text/event-stream`: `tool` (`{name, label}` as each tool runs), `delta` (`{text}`), then `done` (`{message}`) or `error` (`{code, message, note}`). Checks before the stream starts return normal JSON errors: quota (429), conversation full after 40 questions (`CONVERSATION_FULL` 409), 10 per minute. Messages matching the safety filter get a fixed supportive reply without calling the model and don't count toward the quota. |
| GET | `/ai/insights` | 🔐 | Up to 4 rule-based insights (`kind`: attention, suggestion or positive) with the numbers behind each and a link. No model call. |

### Meal plans — `/meal-plans`
⭐ = Premium entitlement, checked on the server (403 `PREMIUM_REQUIRED` otherwise).

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/meal-plans?tag=&diet=` | 🔐 | All published plans with the average day computed from the food database; premium plans are listed with `locked: true` |
| GET | `/meal-plans/{slug}` | 🔐 / ⭐ premium plans | 7 days of meals with per-item and per-day nutrition |
| GET | `/meal-plans/following` | 🔐 | The plan being followed (with swaps applied) and today's day index, or `null` |
| POST | `/meal-plans/{slug}/follow` | 🔐⭐ | Follow a plan (replaces the current one) |
| DELETE | `/meal-plans/following/{id}` | 🔐 | Stop following |
| PUT / DELETE | `/meal-plans/following/{id}/substitutions/{item_id}` | 🔐⭐ | `{food_id, serving_id?, quantity}`: swap a planned food; totals are recalculated. DELETE undoes it. |
| POST | `/meal-plans/following/{id}/log` | 🔐⭐ | `{day_index, meal_type, log_date}`: adds that planned meal (with swaps) to the diary as `source: "meal_plan"` |

### Reports — `/reports`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/reports` | 🔐 | Your reports and their status |
| POST | `/reports` | 🔐⭐ | `{type: weekly\|monthly, format: pdf\|csv, period_start?}`. Defaults to the last full week (Mon-Sun) or month. Generated in the background (`202`); 20 per hour. |
| GET | `/reports/{id}/download` | 🔐 | The PDF or CSV (owner only) |

### Billing — `/billing`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/billing/plans` | 🔓 | Plans and prices from the `plans` table, the free tier's features, the provider and whether it's test mode. The pricing pages read this; prices are never hard-coded. |
| GET | `/billing/subscription` | 🔐 | `is_premium`, `entitlements`, the subscription (plan, status, period, `cancel_at_period_end`), and `activating` while a verified checkout waits for its webhook |
| POST | `/billing/checkout` | 🔐✉️ | `{plan_code}`. Creates the provider subscription and returns what Razorpay Checkout needs. 409 `ALREADY_SUBSCRIBED`; 10 per hour. |
| POST | `/billing/verify` | 🔐 | Razorpay's `{razorpay_payment_id, razorpay_subscription_id, razorpay_signature}`. Checks the HMAC and moves `created` → `pending` (conditional update, so it never undoes an activation that a faster webhook already applied). It **does not** grant Premium. |
| POST | `/billing/cancel` | 🔐 | Cancels at the end of the period; Premium stays until then |
| GET | `/billing/payments` | 🔐 | Payment history with receipt numbers |
| GET | `/billing/receipts/{id}` | 🔐 | Receipt PDF (generated once, then served from private storage). A payment receipt, not a GST tax invoice. |
| POST | `/billing/mock/complete` | 🔐, mock provider only | Test mode: returns what Razorpay Checkout would and queues the signed webhooks Razorpay would send. 404 with a real provider; the mock provider is refused in production. |

### Webhooks — `/webhooks`
| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/webhooks/razorpay` | signature | HMAC-SHA256 of the raw body with `RAZORPAY_WEBHOOK_SECRET` (`X-Razorpay-Signature`); 400 if invalid. The event is stored once per `X-Razorpay-Event-Id` (a replay returns `duplicate`), then applied under a row lock: subscription status by an explicit state machine (older events never overwrite newer state; finished subscriptions never reopen), payments upserted, a receipt issued for each captured payment. Exempt from CSRF and cookie auth. |

### Notifications — `/notifications`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/notifications?limit=&offset=` | 🔐 | Newest first (`Page`). Types: `meal_reminder`, `workout_reminder`, `weigh_in_reminder`, `pr`, `achievement`, `subscription`; each has a title, body and optional app `link`. |
| GET | `/notifications/unread-count` | 🔐 | `{unread}` for the bell (polled every minute) |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | 🔐 | Someone else's id is 404 |
| GET | `/notifications/preferences` | 🔐 | One row per type: `in_app`, `email`, `local_time`, `is_reminder`. Defaults: meal 20:00 and workout 18:00 reminders in the app; weekly weigh-in off; nothing emailed. |
| PUT | `/notifications/preferences` | 🔐 | `{preferences: [{type, in_app, email?, local_time?}]}`; only the types sent change. Email is only possible for reminders and needs a verified address. |

### Admin — `/admin`
🛡️ = role `admin` or `super_admin`, enforced on the router, so every route below has it. A test walks the OpenAPI schema and checks every admin operation returns 401 without a session and 403 for a normal account. Every change writes an audit entry (`admin.*`) with before/after values.

| Area | Method | Path | Notes |
|---|---|---|---|
| Metrics | GET | `/admin/metrics/overview` | Accounts, verified, new (7/30 days), active (1/7/30 days: logged food, a workout, a weigh-in or used AI), Premium, conversion, MRR (yearly plans spread over 12 months), revenue collected in 30 days, food entries, workouts, scans, coach messages, AI cost |
| | GET | `/admin/metrics/timeseries?metric=&days=` | Daily values (India time) for `signups`, `active_users`, `food_logs`, `workouts`, `scans`, `revenue`; 7 to 90 days |
| Users | GET | `/admin/users?q=&role=&status=&limit=&offset=` | Search by email or name |
| | GET | `/admin/users/{id}` | Account, profile summary and activity counts (not the logs themselves), subscription, signed-in devices |
| | PATCH | `/admin/users/{id}` | `{status?, role?, current_password?, reason?}`. Suspending signs the person out everywhere at once. Only a `super_admin` can change roles, and must re-enter their password (`REAUTH_REQUIRED`). Nobody can change their own account or one of equal or higher rank. |
| Foods | GET / POST | `/admin/foods`, `/admin/foods/{id}` | The shared database only (people's custom foods aren't admin data). New foods have source `admin`; calories are checked against the macros. |
| | PATCH | `/admin/foods/{id}` | Names, aliases, category, diet, portions, `is_active` (foods are hidden, never deleted). Nutrients of dataset foods (USDA, INDB) are locked (`NUTRIENTS_LOCKED`); only `admin` foods' nutrients can be edited. |
| | POST | `/admin/foods/{id}/verify?verified=` | |
| | POST | `/admin/foods/import?dry_run=` | UTF-8 CSV up to 2 MB and 2,000 rows: `ref, name, aliases (\| separated), category, diet_type, calories, protein_g, carbs_g, fat_g, fiber_g, sugar_g, sodium_mg, serving_label, serving_grams, source` (per 100 g). Existing `ref`s update. Dry run by default; any row error saves nothing. |
| Exercises | GET / POST / PATCH | `/admin/exercises`, `/admin/exercises/{id}` | Library exercises; hide with `is_active: false` |
| Meal plans | GET / PATCH | `/admin/meal-plans`, `/admin/meal-plans/{slug}` | Followers count; publish, unpublish, free or Premium, name and description. Plan contents come from `seeds/meal_plans.yaml`. |
| Content | GET / POST / PUT / DELETE | `/admin/announcements`, `/admin/announcements/{id}` | Dashboard notices: title, body, optional link (app path or https only), date window, published |
| Billing | GET | `/admin/payments`, `/admin/subscriptions`, `/admin/payment-events?failed_only=` | Read-only |
| Ops | GET | `/admin/audit-logs?action=&actor=&target_id=` | `action` is a prefix, e.g. `admin.` |
| | GET | `/admin/system/health` | Database and migrations, a storage write/read probe, provider modes, failures in the last 24 hours (scans, AI calls, reports, webhooks, stuck webhooks), running jobs |

### Content — `/announcements`
| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/announcements` | 🔐 | Published announcements for today (up to 3), shown on the dashboard |

### Health
| GET | `/health/live`, `/health/ready` | 🔓 | Liveness, and readiness (database ping) |
|---|---|---|---|

## 3. Rate limits (defaults, configurable)

| Endpoint group | Limit |
|---|---|
| `auth/login` | 5 / min per IP+email, 20 / hour per IP |
| `auth/register`, `forgot-password`, `resend-verification` | 3 / hour per email, 10 / hour per IP |
| `nutrition/scans` POST | 30 / day per user (Phase 7: free 0), 10 / min |
| `ai/.../messages` | 60 / day per user (safety replies excluded), 10 / min |
| Public tools | 60 / min per IP |
| Everything else | 300 / min per user |
