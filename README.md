# FitTrack AI

An AI-powered personal fitness and nutrition platform. It combines food logging (including AI food scanning with estimated nutrition), workout logging with progressive-overload tracking, body progress tracking, and an AI coach that answers from your real data.

**Status:** Phases 1–5 are complete: auth and profile, the web app foundation, nutrition (Indian-first food database, food diary, trends), workouts (plans, live set logging, records), progress (weight trend, measurements, private progress photos, trends, data export) AI (meal photo scanning, the FitCoach assistant, dashboard insights; mock mode without an API key) Premium (Razorpay subscriptions with a test-mode simulator, server-side entitlements, Indian meal plans, PDF/CSV reports) and Admin (metrics, users, food database with CSV import, content, payments, audit log, system health). See [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).

## Quick start (API)

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), PostgreSQL 17, and optionally [Mailpit](https://mailpit.axllent.org/) to see emails. With Docker, `docker compose up -d` provides PostgreSQL and Mailpit. Without Docker, see [Local services](#local-services-without-docker).

```powershell
copy .env.example .env          # then set JWT_SECRET (see the comment in the file)
cd apps/api
uv sync                          # install dependencies into apps/api/.venv
uv run alembic upgrade head      # create/upgrade the schema
uv run python -m app.cli seed    # foods, exercises, plan templates, achievements (safe to re-run)
uv run uvicorn app.main:app --reload --port 8000
```

* Interactive API docs: http://localhost:8000/api/docs
* Emails (with `EMAIL_PROVIDER=smtp` and Mailpit running): http://localhost:8025
* Unsafe requests need a CSRF token. Call `GET /api/v1/auth/csrf` first, then send its value in the `X-CSRF-Token` header.

### Checks

```powershell
cd apps/api
uv run pytest                    # uses the fittrack_test database (TEST_DATABASE_URL)
uv run ruff check . ; uv run ruff format --check . ; uv run mypy
uv run alembic check             # models and migrations are in sync
```

## Quick start (web)

```powershell
pnpm install                     # from the repo root
cd apps/web
pnpm dev                         # http://localhost:3000 (the API must be running on :8000)
```

Checks: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build`, and `pnpm test:e2e`. The end-to-end run starts its own API, so stop any dev API on :8000 first. It needs PostgreSQL and Mailpit running.

## Admin account

Roles are never granted through the API. Register the account in the app, then promote it:

```powershell
cd apps/api
uv run python -m app.cli set-role praveenrajlaptop777@gmail.com super_admin
```

### Local services without Docker

The primary dev machine runs portable PostgreSQL 17 and Mailpit from `P:\dev-tools`, because Docker needs hardware virtualization, which is disabled there. They don't start on boot:

```powershell
.\scripts\dev-services.ps1 start   # also: stop, status
```

Set `$env:FITTRACK_TOOLS` if the tools live somewhere else.

## Repository layout

```
apps/api      FastAPI backend (Python, SQLAlchemy, Alembic)
apps/web      Next.js frontend
packages/     shared TypeScript packages (reserved; API types currently live in apps/web/src/lib/api)
docs/         architecture and design documents
scripts/      developer scripts
```

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, directory structure, auth, data flows, routes, deployment, risks |
| [docs/DATABASE.md](docs/DATABASE.md) | PostgreSQL schema, ER diagrams, indexes, retention |
| [docs/API.md](docs/API.md) | REST endpoints, conventions, errors, rate limits |
| [docs/AI_ARCHITECTURE.md](docs/AI_ARCHITECTURE.md) | Food scan pipeline, FitCoach AI tools, safety |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model and security controls |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | Phases 1–9 with deliverables and exit criteria |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | Environment variables |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Workflow and conventions |

**Stack:** Next.js · TypeScript · Tailwind · shadcn/ui · TanStack Query | FastAPI · SQLAlchemy · Alembic · PostgreSQL | Redis/ARQ · S3-compatible storage · Razorpay · Claude (via provider abstraction)
