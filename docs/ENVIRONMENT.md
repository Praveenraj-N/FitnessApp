# FitTrack AI — Environment Configuration

Copy `.env.example` to `.env` (API) and `apps/web/.env.local` (web) for local development. **Never commit real values.** Production secrets live in the hosting platforms' secret stores.

`APP_ENV` is one of `development`, `test` or `production`. Each environment uses its own database, bucket and provider keys. Production refuses to start with a placeholder `JWT_SECRET`, `EMAIL_PROVIDER=console`, `PAYMENT_PROVIDER=mock`, `STORAGE_PROVIDER=local` or `JOB_QUEUE=in_process`.

## Backend (`apps/api`)

| Variable | Required | Example / default | Purpose |
|---|---|---|---|
| `APP_ENV` | yes | `development` | Environment switch |
| `APP_BASE_URL` | yes | `http://localhost:3000` | Public web URL used in email links |
| `API_BASE_URL` | yes | `http://localhost:8000` | Direct API URL (webhooks) |
| `LOG_LEVEL` | no | `INFO` | |
| `DATABASE_URL` | yes | `postgresql+asyncpg://fittrack:fittrack@localhost:5432/fittrack` | Primary DB. `postgres://` and `postgresql://` URLs from hosts are converted to the asyncpg driver. |
| `TEST_DATABASE_URL` | tests | `…/fittrack_test` | Isolated test DB |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | no | `10` / `10` | Connection pool |
| `JWT_SECRET` | yes | 64 random hex characters | Access token signing |
| `JWT_ISSUER` / `JWT_AUDIENCE` | no | `fittrack-api` / `fittrack-web` | |
| `ACCESS_TOKEN_TTL_MIN` / `REFRESH_TOKEN_TTL_DAYS` | no | `15` / `30` | |
| `COOKIE_SECURE` | no | `false` in dev, forced `true` in prod | |
| `CORS_ORIGINS` | dev | `http://localhost:3000` | Not used in prod (same-origin proxy) |
| `RATE_LIMIT_ENABLED` | no | `true` | |
| `RATE_LIMIT_STORAGE_URI` | prod | `async+memory://` | Memory counts per process. In production use a shared store, e.g. `async+redis://…` (Render Key Value) |
| `ACCOUNT_DELETION_GRACE_DAYS` | no | `14` | Days between a deletion request and the purge |
| `JOB_QUEUE` | prod | `in_process` \| `postgres` | `postgres` stores jobs in the `jobs` table for `python -m app.worker`, which also runs the schedule (reminders, purges, reconciliation). Required in production. |
| `WORKER_CONCURRENCY` / `WORKER_POLL_SECONDS` / `JOB_TIMEOUT_SECONDS` | no | `4` / `2` / `300` | Worker tuning |
| `FORWARDED_ALLOW_IPS` | prod | `127.0.0.1` (image default) | Read by uvicorn: which proxies may set `X-Forwarded-For`. `*` only when the API is private. |
| `SESSION_ABSOLUTE_TTL_DAYS` | no | `90` | Hard cap on a session regardless of refreshes |
| `EMAIL_VERIFY_TOKEN_TTL_HOURS` / `PASSWORD_RESET_TOKEN_TTL_MIN` | no | `24` / `30` | |
| `EMAIL_PROVIDER` | yes | `console` \| `smtp` \| `resend` (`memory` is used by tests) | `console` logs emails; `smtp` + Mailpit shows them at http://localhost:8025 |
| `EMAIL_FROM` | yes | `FitTrack AI <no-reply@example.com>` | |
| `EMAIL_API_KEY` | if resend | | |
| `SMTP_HOST` / `SMTP_PORT` | if smtp | `localhost` / `1025` (Mailpit) | |
| `STORAGE_PROVIDER` | yes | `local` \| `s3` | |
| `STORAGE_LOCAL_DIR` | if local | `./var/storage` | |
| `S3_ENDPOINT_URL` | if s3 | `http://localhost:9000` (MinIO) / R2 endpoint | |
| `S3_REGION` / `S3_BUCKET_PRIVATE` | if s3 | `auto` / `fittrack-private` | |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | if s3 | | Secrets; never commit |
| `UPLOAD_MAX_BYTES` | no | `10485760` | Largest accepted photo upload (10 MB) |
| `AI_VISION_PROVIDER` / `AI_LLM_PROVIDER` | yes | `mock` \| `anthropic` | |
| `ANTHROPIC_API_KEY` | if anthropic | | AI provider key |
| `ANTHROPIC_WORKSPACE_ID` | if the key has no workspace | `wrkspc_…` | Sent as the `anthropic-workspace-id` header. Not needed for keys created inside a workspace. |
| `AI_VISION_MODEL` / `AI_COACH_MODEL` | no | `claude-opus-5` / `claude-opus-5` | Change models without a code change |
| `AI_VISION_EFFORT` / `AI_COACH_EFFORT` | no | `medium` / `high` | Model effort level; lower is faster and cheaper |
| `AI_VISION_TIMEOUT_S` / `AI_COACH_TURN_TIMEOUT_S` | no | `30` / `60` | Per scan call; per coach turn (all tool rounds) |
| `AI_SCAN_DAILY_LIMIT` / `AI_COACH_DAILY_LIMIT` | no | `30` / `60` | Per user, reset at the user's midnight |
| `SCAN_RETENTION_DAYS` | no | `30` | The worker's daily `purge_scans` deletes older scan images |

With `mock` providers the whole pipeline runs (tools, database nutrition, streaming) and the UI says it's demo mode. `anthropic` requires `ANTHROPIC_API_KEY`; the app refuses to start without it.
| `PAYMENT_PROVIDER` | yes | `mock` \| `razorpay` | `mock` simulates Razorpay (signed checkout and webhooks, no money moves) and is refused in production |
| `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` | if razorpay | test keys outside prod | |
| `RAZORPAY_WEBHOOK_SECRET` | if razorpay | | Webhook HMAC. The API refuses to start with `razorpay` unless all three Razorpay secrets are set. |
| `RAZORPAY_PLAN_PREMIUM_MONTHLY` / `RAZORPAY_PLAN_PREMIUM_YEARLY` | if razorpay | `plan_...` | Razorpay plan IDs (differ between test and live mode), read by `python -m app.cli seed-plans`. Prices themselves are in `seeds/plans.yaml`. |
| `SENTRY_DSN` | no | | Error monitoring for the API and worker. Empty sends nothing. Bodies, cookies, auth headers and user data are stripped. |
| `SENTRY_TRACES_SAMPLE_RATE` | no | `0` | Performance tracing share (0 to 1) |

## Frontend (`apps/web`)

| Variable | Required | Example | Purpose |
|---|---|---|---|
| `API_INTERNAL_URL` | yes | `http://localhost:8000` | Rewrite target for `/api/v1/*` (server-side only). Read at **build time**, so set it before `next build` (a Docker build argument). |
| `NEXT_PUBLIC_APP_URL` | yes | `http://localhost:3000` | Canonical URLs and metadata |
| `NEXT_PUBLIC_RAZORPAY_KEY_ID` | no | | Not needed: the API returns the public key with each checkout |
| `NEXT_PUBLIC_SENTRY_DSN` | no | | Browser error reporting |

Only `NEXT_PUBLIC_*` variables reach the browser, and none of them may contain secrets.

## Behind a proxy

The API uses the connecting client's IP for rate limits and audit logs. In production, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy IPs>` so the real client IP is taken from `X-Forwarded-For`, but only when the request comes from a trusted proxy.
