# FitTrack AI: web app

Next.js 16 (App Router) frontend. See the repository [README](../../README.md) for setup.

| Command                        | What it does                                                                                      |
| ------------------------------ | ------------------------------------------------------------------------------------------------- |
| `pnpm dev`                     | Dev server on http://localhost:3000 (needs the API on :8000)                                      |
| `pnpm build` / `pnpm start`    | Production build / server                                                                         |
| `pnpm lint` / `pnpm typecheck` | ESLint / TypeScript                                                                               |
| `pnpm test`                    | Vitest unit and component tests                                                                   |
| `pnpm test:e2e`                | Playwright end-to-end + accessibility tests (starts its own API; stop any dev API on :8000 first) |
| `pnpm gen:api`                 | Regenerate `src/lib/api/schema.d.ts` from the API's OpenAPI spec                                  |

Notes:

- `/api/v1/*` is proxied to the API (`next.config.ts`), so auth cookies are first-party. `API_INTERNAL_URL` is read at **build time** for this rewrite.
- Route gating lives in `src/proxy.ts` (Next 16's replacement for `middleware.ts`). It is UX only; the API authorizes every request.
- UI primitives in `src/components/ui` come from shadcn/ui (Base UI flavour) and are ours to edit.
- `node scripts/screenshots.mjs <dir>` walks the main flows and saves screenshots for design review.
