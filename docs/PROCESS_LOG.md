# Jr Sanzy -- process log

Running record of what was built, verified, decided and blocked. Newest phase at the
bottom. Add an entry at the end of every working session.

## 2026-11-16 -- PRD review

- Read all 49 pages of the PRD (13 phases: 0-11 plus 7b).
- Toolchain on the laptop: Git 2.53, uv 0.13, Python 3.12 (via uv), Node 24, npm 11.
  Missing: `gh` CLI, local Postgres. 40 GB free disk.
- PRD contradictions found, and how they will be resolved (the more specific requirement wins):
  - Phase 9 says triage uses `sensitive=True`; FR-EMAIL-6 sends job-alert senders with
    `sensitive=False`. Follow FR-EMAIL-6.
  - `food_logs.source` lists `photo`, `manual`; FR-VOICE-9 needs `voice`. Add it.
  - FR-WAKE-4 wake-type signals omit `laptop_logon` / `laptop_unlock`. Treat both as
    wake-type, per FR-DESK-1.
  - `wake_events.greeting_spoken` and `user_settings.laptop_greeting_enabled` are required
    by FR-DESK but missing from the section 5 tables. Add them.
- Open questions still needing an answer from Sanjay:
  - Voice transcripts: allowed on free-tier models, or sensitive? (before Phase 7b)
  - Phase 4 test database: install Postgres locally, or use a Supabase branch? (Docker is
    not allowed in V1.)

## 2026-11-16 -- Phase 0: Prep

Built:
- `git init` on `main`; `CLAUDE.md` (PRD 11.1), `.gitignore`, `README.md`.
- `docs/PRD.pdf` (authoritative) and `docs/PRD.md` (text extraction; tables scrambled).
- `docs/decisions/0001-option-c-architecture.md`. The "Alternatives considered" section is
  inferred, because the PRD does not record Options A and B.

Done when:
- [x] Repo has `docs/PRD.md`, `CLAUDE.md`, `.gitignore` (local).
- [x] GitHub repo created: https://github.com/sanjaysurya10/Jr-Sanzy-AI (set as `origin`;
      empty until the first push). Note: the PRD names it `jr-sanzy`.
- [ ] All tools install and run -- Git, Python, uv, Node confirmed; VS Code not checked.
- [x] ADR 0001 written (inferred section to be confirmed).

## 2026-11-16 -- Phase 1: Backend skeleton

Built:
- `backend/` with uv; FastAPI app factory (`app/main.py`), `core/config.py`,
  `core/errors.py` (standard error body, PRD 6.1), `core/logging.py` (JSON logs with
  request id, NFR-8).
- `GET /api/v1/health` returning `{status, version}`. The `db` field arrives in Phase 4.
- ruff, mypy (strict), pytest; `.github/workflows/ci.yml` backend job.

Verified locally: ruff clean, mypy clean, 13 tests pass, 98% coverage; a running uvicorn
returned `{"status":"ok","version":"0.1.0"}` and `/docs` returned 200.

Done when:
- [x] `uv run uvicorn app.main:app --reload` serves `/api/v1/health`.
- [x] `/docs` shows the OpenAPI page.
- [x] CI green on push -- backend job passed in run 43926855589 (see first push below).

## 2026-11-16 -- Phase 2: Frontend skeleton

Built:
- Scaffolded `frontend/` with create-next-app: Next.js 16.4, React 19.3, Tailwind 4,
  TypeScript strict, ESLint.
- Layout: `Sidebar` (icons at 768-1023 px, full at 1024 px and up), `BottomNav` (below
  768 px; Home, Tasks, Food, Decisions, More -- More opens Inbox, History, Settings),
  `Header` (local date, bell with pending-decision count, avatar). Safe-area padding,
  light and dark themes from the system setting.
- Dashboard with static placeholder data (`src/lib/placeholder.ts`): `BriefingCard`,
  `PriorityBoard` / `PriorityColumn` / `TaskItem`, `DecisionCentre`, `ActivityFeed`.
  UI primitives: `Card`, `Badge`, `EmptyState`.
- Vitest + React Testing Library; frontend job added to `ci.yml`.

Decisions and deviations:
- Tailwind 4 is configured in CSS (`src/app/globals.css`), so there is no
  `tailwind.config.ts` as listed in PRD 3.3.
- Vitest 5 needs `@types/node` 22 or newer; the scaffold pinned 20. Bumped to 24 to match
  the installed Node, instead of forcing the install.
- `FoodSummary` and `UsageWidget` are left for Phases 8 and 7; Phase 2 does not list them.
- Nav links to `/tasks`, `/food`, `/inbox`, `/decisions`, `/history`, `/settings` return
  404 until those pages are built in later phases.
- CI runs `npx next typegen` before `tsc`, because `next-env.d.ts` is git-ignored.

Verified locally: ESLint clean, `tsc --noEmit` clean (also from a clean checkout state),
12 tests pass, `next build` succeeds. In the browser at each width, no horizontal scroll
and no console errors:
- 375 px: no sidebar, bottom nav shown, one column, Critical and High open, Normal and
  Low collapsed, smallest tap target 44 px.
- 768 px: 64 px icon sidebar, no bottom nav, priority columns 2 x 2.
- 1280 px: 224 px sidebar, four equal columns (239 px each).

Done when:
- [x] `npm run dev` shows the dashboard at localhost:3000.
- [x] Layout correct at 375 px, 768 px and 1280 px.
- [x] CI green -- run 43926855589 on `phase-2-frontend-skeleton` (commit 83a86cd):
      backend and frontend jobs both passed.

## 2026-11-16 -- Commits and first push

- Git identity set for this repo only (`git config` without `--global`).
- `phase-1-backend-skeleton` (c8f386d) and `phase-2-frontend-skeleton` (83a86cd) pushed to
  `origin`. `main` is not pushed; merging into it goes through a PR (PRD 10.6).
- GitHub started a CI run for the Phase 2 branch only. The Phase 1 "CI green on push" box
  is ticked on the strength of that run's backend job, which checks the same backend code.

## 2026-11-16 -- Phase 3: Connect frontend and backend

Built:
- Backend: `CORS_ORIGINS` setting (comma-separated, default `http://localhost:3000`) and
  CORS middleware as the outermost layer, so error responses carry CORS headers too.
- Frontend: `src/lib/api/client.ts` (`apiFetch` + typed `ApiError`), generated
  `src/lib/api/schema.d.ts`, `npm run gen:api`, TanStack Query provider, `useHealth` hook
  and `BackendStatus` in the header.
- `frontend/.env.example` with `NEXT_PUBLIC_API_URL`; `backend/.env.example` gains
  `CORS_ORIGINS`.

Decisions and deviations:
- `apiFetch` does not attach a bearer token yet; there is no session until Phase 4.
- `gen:api` reads `http://localhost:8000/openapi.json`, so the backend must be running.
  The URL is fixed in the script because `$API_URL` does not expand in npm scripts on Windows.
- A missing `NEXT_PUBLIC_API_URL` raises `CONFIG_ERROR` instead of silently falling back
  to localhost, so a misconfigured deploy is visible.
- New packages, both named in PRD 3.1: `@tanstack/react-query`, `openapi-typescript`.

Verified locally: backend ruff, mypy and 20 tests pass (99% coverage); frontend ESLint,
`tsc --noEmit` and 20 tests pass. In the browser: header shows "Backend: OK" from the
real API (also at 375 px, no overflow); with the backend stopped it shows
"Backend: unreachable" and the dashboard still renders, with no error overlay.

Done when:
- [x] Dashboard shows "Backend: OK" from the real API.
- [x] Stopping the backend shows an error state, not a crash.
- [x] `npm run gen:api` regenerates types.

CI: run 43927770255 on `phase-3-connect` (commit 329b22e) passed, backend and frontend jobs.

## 2026-11-23 -- Phase 4: Database and auth (backend half)

Built (branch `phase-4-db-auth`):
- SQLAlchemy base with UUID, timestamp and user-owned mixins; models for `users`,
  `user_settings`, `api_keys`, `tasks`, `activity_logs`; Alembic migration 0001 that enables
  RLS (no policies) on every table including `alembic_version`.
- `TokenVerifier` (FR-AUTH-3): JWKS-based ES256/RS256 verification with signature, expiry,
  issuer and audience checks; HS256 accepted only when `SUPABASE_JWT_SECRET` is set.
- `get_current_user` upserts the user and default settings on first sight.
- Tasks CRUD (`/tasks`), `/me`, `/dashboard` (greeting, tasks grouped by priority with
  totals, 10 latest activity entries), `/health` now reports `db`. Activity log entries for
  task create, complete, reopen and delete.
- Packages (all named in PRD 3.1): sqlalchemy, alembic, psycopg, pyjwt, tzdata.

Decisions and deviations:
- Test database: the existing Postgres 18 service on this laptop needs the `postgres`
  superuser password, which must not be shared in chat. A Supabase branch was priced at
  about EUR 0.01/hour, which breaks COST-1 without approval. Instead a private Postgres
  instance was created at `%LOCALAPPDATA%\JrSanzy\pgdata` on port 5433 (login role
  `jr_sanzy_local`, databases `jr_sanzy_dev` and `jr_sanzy_test`). The existing service is
  untouched. Start it with `pg_ctl -D "%LOCALAPPDATA%\JrSanzy\pgdata" start`; it does not
  auto-start after a reboot.
- `backend/.env` holds a generated local password and is git-ignored. `SUPABASE_URL` there
  is a placeholder until the real project exists.
- The test suite drops and recreates the `public` schema of `TEST_DATABASE_URL` on every run.
- Each test runs in a rolled-back transaction; the real migrations build the schema.
- `app.main:app` is built lazily so importing `create_app` needs no production settings.
- `/health` returns 200 with `db: "error"` when the database is down, so cold-start waits
  still see the server answer.

Verified locally: ruff clean, mypy strict clean, 146 tests pass against real Postgres,
98% coverage.

Done when (frontend half still to build):
- [ ] Log in, create, complete and delete tasks; the dashboard updates.
- [x] Request without a token returns 401 (checked for every non-public route).
- [x] Test confirms RLS is enabled on every table.
- [x] Integration tests for tasks CRUD pass.

## 2026-11-23 -- Phase 4: Database and auth (frontend half, Supabase project)

Supabase:
- Free project "Jr Sanzy" created in the Sanzy Org, region eu-west-1, quoted EUR 0/month
  (cost confirmed with the user first). Project ref `udwdtjoipzihxkyadskj`.
- Its JWKS endpoint serves one ES256 (P-256) key, which the backend verifier supports.
- The database password was not issued to us, so the backend still points at the local dev
  database. The Supabase migration run waits for the user to reset the DB password in the
  dashboard and put the connection string into `backend/.env`.
- Public URL and publishable key are in `frontend/.env.local` (git-ignored) and
  `frontend/.env.example` holds placeholders. `backend/.env` has the real `SUPABASE_URL`.

Built (branch `phase-4-frontend`):
- `lib/supabase.ts` (lazy client), `AuthProvider` + `useAuth`, `AuthGuard`, `/login` with
  `LoginForm`, `SignOutButton` in the header.
- `apiFetch` sends the bearer token; on 401 it refreshes the session once and retries, then
  signs out (FR-AUTH-4).
- Route groups: `app/(app)/` holds the shell (sidebar, header, bottom nav) behind the guard;
  `/login` sits outside it.
- Hooks `useDashboard` (refetch on focus and every 60 s), `useTasks` (cursor pagination),
  `useCreateTask`, `useUpdateTask` (optimistic status change with rollback), `useDeleteTask`.
- `/tasks` page: add, edit, complete, reopen, delete (two-step confirm), filters, search,
  load more. Dashboard now shows real data: greeting, priority columns with true totals,
  real activity feed. Briefing and decisions show empty states until Phases 9-10.
- `lib/api/types.ts` only aliases generated types; `placeholder.ts` is deleted.
- CI: backend job gets a Postgres 17 service container and `TEST_DATABASE_URL` (PRD 10.2).

Verified locally: ESLint, `tsc --noEmit` and `next build` clean; 38 frontend tests pass.
Against the running app: an unauthenticated visit to `/tasks` or `/` redirects to `/login`;
the login form renders without overflow at 375 px with 44 px targets.

NOT verified: signing in and the create/complete/delete flow in the browser, because that
needs the user's Supabase login. No credentials were entered anywhere.

Done when:
- [x] Log in, create, complete and delete tasks; the dashboard updates. Confirmed by the user
      with their real Supabase login on 2026-11-23; delete confirmed working afterwards.
- [x] Request without a token returns 401.
- [x] Test confirms RLS is enabled on every table.
- [x] Integration tests for tasks CRUD pass.

Security note for the user: Supabase allows public sign-ups by default. Every valid token
creates a backend user, so after creating the real login, disable "Allow new users to sign
up" in Supabase Auth settings.

## 2026-11-23 -- Phase 4: first real login

The user created their Supabase Auth user and signed in themselves in the browser pane
(no credentials were handled by Claude). Observed afterwards:
- Dashboard loaded with greeting "Good afternoon." and four empty priority columns; header
  showed "Backend: OK".
- Network log: OPTIONS then POST /api/v1/tasks returned 201, PATCH /api/v1/tasks/{id} returned
  200, and /api/v1/dashboard was refetched after each change. All calls were authorised by
  the real Supabase token, so the JWKS verification path works against the live project.
- Activity feed showed "Created" then "Completed" for the user's test task.
- Supabase reports `disable_signup: true`, so public sign-ups are already off.

Dev-only console error: Next.js logs "Could not validate that a segment in your UI has
instant navigation" for `/` and `/tasks`, because the login guard renders "Loading..." before
the pages. Added the documented opt-out `export const instant = false` to
`app/(app)/layout.tsx`. Could not confirm in the pane that the message stopped (the pane's
console log is cumulative); it is dev-only and harmless. Lint, `tsc`, 38 tests and
`next build` pass with the change.

## 2026-11-23 -- Merge to main

- The user approved merging. History was a single linear chain, so `main` was created at the
  tip of `phase-4-frontend` (d2cf24f) with each phase's commits intact; no merge commits.
  Pushed with tags `v0.1.0` (Phases 0-1), `v0.2.0` (Phase 2) and `v0.3.0` (Phase 3).
- `v0.4.0` deliberately not tagged: Phase 4 still has an unticked box (delete not tried in the
  UI, migration not yet run on Supabase).
- CI on `main` (run 45211654332) passed, backend and frontend.
- Findings, for the user to decide:
  - The GitHub repo is **public**, but PRD 9 says private until Phase 11.
  - GitHub's default branch is still `phase-1-backend-skeleton`; it should be `main`
    (repo Settings -> Branches).
  - Commits carry the user's Gmail address as author; that is visible while the repo is public.
- Secret scan of all history: no `.env` files, keys, tokens or real connection strings. Only
  placeholders in `*.env.example` and dummy URLs in tests and CI. The Supabase project ref
  appears in this log; it is not a secret.
- No PRs were used (no `gh` CLI), so PRD 10.6's PR step was skipped at the user's request.
- Decision (user, 2026-11-23): keep the repo public. Commit history is not rewritten; the
  author email stays visible. Default branch should still be switched to `main` in GitHub settings.

## 2026-11-23 -- Phase 4: migration on Supabase

- The user put the Supabase **Session pooler** connection string into `backend/.env`
  (the direct connection is IPv6-only, which may fail from the laptop and from Render).
  `?sslmode=require` was appended per PRD 10.5; client-to-pooler TLS confirmed.
- Before migrating, the project's `public` schema was empty. `alembic upgrade head` then
  created all tables at revision 0001. Verified on Supabase: `users`, `user_settings`,
  `api_keys`, `tasks`, `activity_logs` and `alembic_version` all have RLS enabled; 0 policies.
- `TEST_DATABASE_URL` still points at the private local Postgres (port 5433), so the test
  suite, which drops and recreates its schema, cannot touch the Supabase data.
- Supabase security advisor: 6 INFO "RLS enabled, no policy" (intentional, PRD 5.2) and one
  WARN, leaked-password protection disabled. That feature is a paid-plan option, so it is not
  enabled (COST-1); the single login uses a password the user chose.
- Backend restarted on Supabase: `/api/v1/health` reports the database reachable.
- The user's earlier test task lives in the local dev database, not in Supabase.

## 2026-11-23 -- Phase 4 complete

All four "Done when" boxes are ticked. Code is unchanged since `main` (d2cf24f), so tag
`v0.4.0` was placed there. Next is Phase 5 (deploy), which needs the user's Render and
Vercel accounts, created without payment methods.

## 2026-11-23 -- Phase 5: Deploy (preparation)

- User confirmed Render and Vercel accounts exist, both on free Hobby plans, no payment methods
  (their screenshots showed the Vercel Hobby dashboard and a Render Hobby workspace).
- Recorded each provider's free-tier terms with today's date in
  `docs/decisions/0002-free-tier-terms.md`, read from the providers' own pages. Notable:
  Supabase allows only 2 active free projects (the account now has exactly 2), pauses after a
  week idle and has no free backups; Render spins down after 15 minutes idle (about a minute
  to wake).
- Tested the exact Render build and start commands from a fresh clone of `main` with
  production settings: `uv sync --frozen` succeeded; `/api/v1/health` returned
  `{"status":"ok","db":"ok"}` against Supabase; `/dashboard` returned 401 without a token;
  CORS header sent only for the allowed origin. The temporary clone, which held a copy of
  `backend/.env`, was deleted afterwards.
- A first attempt cloned the repo's default branch and got Phase 1 code: GitHub's default
  branch is still `phase-1-backend-skeleton`. Render and Vercel deploy the default branch
  unless told otherwise, so the user must switch it to `main` first (now step 0 of the guide).
- Wrote `docs/DEPLOY.md` with exact settings. Migrations stay a documented manual step
  (`uv run alembic upgrade head`), as PRD 5 allows.
- No Render or Vercel configuration was done by Claude: both dashboards need the user's login,
  and secrets (DATABASE_URL) are typed in by the user.

## 2026-11-23 -- Phase 5: deployed, and a Supabase quota warning

Deployed (user clicked through the dashboards; Claude verified from outside):
- Backend: Render free web service `Jr-Sanzy-AI`, Frankfurt, branch `main`, root `backend`,
  build `pip install uv && uv sync --frozen`, start `uv run uvicorn app.main:app --host 0.0.0.0
  --port $PORT`, health check `/api/v1/health`. Live at https://jr-sanzy-ai.onrender.com.
  First attempt showed a $7/month instance selected by default; the user switched it to Free
  ($0) before deploying. The default region offered was Ohio; changed to Frankfurt.
- Frontend: Vercel Hobby project `jr-sanzy-ai`, root `frontend`, live at
  https://jr-sanzy-ai.vercel.app. The optional Supabase integration was declined so no
  extra keys reach Vercel.
- `CORS_ORIGINS` on Render now lists `http://localhost:3000` and the Vercel URL. Verified:
  both allowed, including the Authorization preflight; a random origin and a preview-style
  origin are blocked.
- Scan of the deployed JavaScript: contains the Render API URL and Supabase URL; no
  `service_role`, no `localhost:8000`, no database URL.
- Supabase URL Configuration: two redirect URLs added by the user; Site URL to be confirmed.

Incident: Supabase banner "Grace period is over" on Sanzy Org (free plan).
- Usage page: egress 14.5 GB of 5 GB (290%), about 650 MB every day since early November,
  which predates Jr Sanzy (created today). Database size 0.511 of 0.5 GB.
- Per-project database sizes: Jr Sanzy 11 MB (0 tasks, 1 user), Dockcast 473 MB. The older
  traffic and size belong to the user's other project, Dockcast.
- Risk: under the Fair Use Policy the organisation's projects can be restricted and answer
  402. Nothing was blocked at the time; backend health, Vercel and Supabase auth all
  responded. Quotas reset on 2 December (billing cycle 2 Nov to 2 Dec).
- Action (user's decision, done by the user): pause Dockcast. Its status read PAUSING.
  Usage figures can take up to an hour to refresh. No paid plan was bought.
- Lesson recorded for ADR 0002: Supabase free quotas are shared across every active project
  in the organisation, so another project can push Jr Sanzy over its limits.

Not yet confirmed: the user signing in on the live site and adding, completing and deleting a
task, and the Supabase quota banner clearing. Phase 5 stays open until both are confirmed.

## 2026-11-23 -- Phase 5 complete

The user signed in on https://jr-sanzy-ai.vercel.app and added, completed and deleted a task
on the live site ("All worked").

Done when:
- [x] Login and tasks work on the live Vercel URL from the laptop.
- [x] No secrets in the repo or in `NEXT_PUBLIC_*` variables except the Supabase anon key and
      URL (deployed JavaScript scanned; repo history scanned).

Still to watch: the Supabase quota banner should clear after Dockcast was paused (figures
refresh within about an hour). If it does not, the organisation stays at risk of 402 responses
until the quota resets on 2 December.

Next: Phase 6 (PWA and notifications). Needs the user's iPhone (install from Safari, then a
test push) and the live site, which now exists.

## 2026-11-30 -- Phase 6: PWA and push notifications (built, awaiting the iPhone check)

Backend (branch `phase-6-pwa-push`):
- New dependency `pywebpush` (named in PRD 3.1; the user approved starting Phase 6).
- `push_subscriptions` table (endpoint unique, p256dh, auth, user_agent, last_success_at),
  migration 0002 with RLS and no policies. Applied to Supabase after tests passed.
- `NotificationService` with a channel interface (`web_push` now, `apns` later) and the
  kinds listed in FR-NOTIF-4. Subscriptions the push service reports as 404 or 410 are
  deleted (FR-NOTIF-2); other failures are counted and kept.
- Endpoints: `GET /push/vapid-public-key`, `POST /push/subscribe` (upsert by endpoint),
  `DELETE /push/subscribe` (own subscriptions only, idempotent), `POST /push/test`.
- VAPID keys generated locally into the git-ignored `backend/.env`; only the public key was
  ever displayed. Settings `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`.

Decisions:
- `VAPID_SUBJECT` is the app's web address, not the user's email: push services see it.
- Subscribe endpoints are restricted to the real push services (Google, Mozilla, Apple, Windows)
  by host. The server later POSTs to the endpoint, so an arbitrary URL must never be accepted.
- The Next.js PWA guide's push example uses a server action; not used. All logic stays in
  FastAPI (CLAUDE.md rule 1); only its client-side pattern was borrowed.
- Next.js 16 emits `mobile-web-app-capable` but not `apple-mobile-web-app-capable`; the latter
  is added explicitly because the PRD asks for it and Safari on iOS reads it.
- Icons are a plain "JS" monogram on the brand colour (192, 512, maskable 512, apple-touch 180),
  drawn with Windows' built-in drawing library. Replace them if a real logo exists.
- The Settings page contains only the notification card for now; the rest of PRD 4.14 belongs
  to later phases.
- iOS only allows push for an installed Home Screen app, so Settings shows install steps (not a
  button that cannot work) when opened in a Safari tab. The permission prompt is only requested
  from a tap, as the first action of the handler (FR-NOTIF-1).
- The private test Postgres (port 5433) does not restart with the laptop; it was started again
  this session (`pg_ctl`, see the earlier entry).

Frontend:
- `public/manifest.webmanifest`, icons, `public/sw.js` (push, notification click, offline page;
  only page loads are intercepted, so API responses are never cached), `public/offline.html`,
  no-cache header for `/sw.js`, theme colours, Apple tags, service worker registration.
- `lib/push.ts`, `usePushNotifications`, `NotificationToggle`, `/settings` page.

Verified locally: backend ruff, mypy strict, 219 tests pass (99% coverage), including a test
that sends a real encrypted push to a local server and verifies the VAPID signature. Frontend
ESLint, `tsc`, 115 tests pass (including the service worker run in a sandbox with fake push and
offline events), `next build` succeeds. In Chrome-based browser: service worker registered and
activated at scope `/`, manifest loads (3 icons, standalone), cache holds only the offline page
and one icon, `/sw.js` served with no-cache, Apple tags present.

NOT verified (needs the user's iPhone and the deployed backend): install from Safari, the
permission prompt, and a real notification arriving. Render also needs the three `VAPID_*`
variables before the live Settings page can subscribe.

Done when:
- [x] Installed on the iPhone from Safari, opens full screen from the icon.
- [x] Test notification arrives on the iPhone.
- [ ] Same tasks visible on laptop and iPhone; a change on one shows on the other after refresh.

## 2026-11-30 -- Phase 7: model router, budget controller, usage (built; real Gemini call pending)

Started at the user's request ("build phase 7") while Phase 6's iPhone boxes were still open;
the PRD normally forbids that, so it is recorded here.

New dependencies, both named in PRD 3.1: `google-genai` (Gemini SDK) and `httpx` (moved from dev
to runtime). `openai` deliberately not added (PRD: optional, after budget approval).

Backend (branch `phase-7-model-router`):
- `app/llm/`: `router.py` (`generate()`), `budget.py`, `pricing.py`, `errors.py`, `tasks.py`,
  `prompt_library.py`, `usage.py`, `providers/base.py`, `providers/gemini.py`, and prompt files
  `food_estimate.md`, `email_triage.md`, `briefing.md` loaded at startup.
- Migration 0003: `llm_usage` and `budget_changes` (RLS on, no policies). Applied to Supabase;
  all nine tables verified with RLS, and the Supabase security advisor shows only the expected
  "RLS enabled, no policy" notices.
- Endpoints: `GET /usage/summary`, `GET /usage`, `PATCH /settings/budget`; `/dashboard` gains a
  `usage` snapshot (FR-DASH-1).
- Settings `GEMINI_API_KEY`, `GEMINI_TIER`; `scripts/llm_debug.py` for the real-call check.
- Cursor helpers moved to `app/core/pagination.py` (shared by tasks and usage).
- Decisions, prices and the privacy answer are in `docs/decisions/0003-model-router-and-budget.md`.

Facts checked on Google's pages today: model `gemini-3.5-flash-lite`, paid $0.30 in / $2.50 out per
million tokens; free tier is "used to improve our products", paid tier is not; `gemini-2.5-flash`
is deprecated.

Frontend: Settings gains "AI usage and budget" (figures, calls by task and provider, stale-price
warning, spending-limit form, recent-calls table); the dashboard gains `UsageWidget`; the activity
feed labels budget events.

Verified locally: backend ruff, mypy strict and 394 tests pass (99% coverage); `router.py`,
`budget.py`, `pricing.py` and the Gemini provider have 100% line and branch coverage. Frontend
ESLint, `tsc`, 145 tests and `next build` pass. The new Gemini provider is tested against real SDK
response objects with a fake client; no test calls a real API.

NOT verified: a real Gemini call (needs the user's `GEMINI_API_KEY`), and the new Settings and
dashboard screens in a browser, because sign-in is blocked while Supabase Auth is restricted.
No hard spending limit exists because no paid provider exists yet.

Done when:
- [x] Unit tests cover every branch in `router.py` and `budget.py` (100% line and branch).
- [x] A real Gemini call from the debug script logs a usage row (verified 2026-12-01: ok via gemini-3.5-flash-lite, 296 in / 206 out, EUR 0.00; `--sensitive` was refused with NO_ELIGIBLE_PROVIDER and logged).
- [x] With budget 0, a call to a paid-only chain is blocked and logged as blocked (tested).
- [x] Hard limit in any paid provider console, or no paid provider yet (none yet; see ADR 0003).

## Blockers

- Supabase Auth restricted (HTTP 402) until the egress quota resets around 2 December: no sign-in,
  so Phase 6's push test and a browser look at Phase 7's screens wait.
- Phase 6 needs the user's iPhone and the three VAPID variables on Render (added).
- Phase 7 needs the user's Gemini API key for the real-call check.
- Open decision: voice transcripts on free-tier models or treated as sensitive (before Phase 7b).

## 2026-12-01 -- UI redesign: cyan command-center look (branch phase-ui-redesign)

User-requested, not a PRD phase. Design agreed from concept figures: futuristic HUD style, follows the
phone's dark/light setting, cyan accent, persistent assistant orb, subtle HUD detail, phone first.

Built:
- Theme tokens in `globals.css` (light and dark, plus critical/high/ok status colors); hardcoded
  red/orange/green/blue classes replaced with tokens.
- `Orb` component (idle, thinking, listening, alert; reduced-motion respected). Shown in the header
  (alert when decisions pending), sidebar and login.
- Restyled login, header, sidebar, cards, priority columns; added an iPhone install guide to Settings.

Verified: eslint, `tsc --noEmit`, 145 tests pass; login checked in dark and light in the browser.
NOT verified: signed-in screens (Supabase sign-in restricted until about 2 Dec).
Not built: quick-capture bar and orb tap action (need Phase 7b/8 features); a laptop mockup.

## 2026-12-07 -- Live checks after the Supabase restriction lifted

- User reset their password (SQL editor) and signed in to the live app; dashboard works.
- Test push received on the iPhone (user's report) and in the installed desktop app (screenshot).
- Settings "AI usage and budget" loads on the live site.
- Fixed a double orb on laptop (77f4a8e, merged).
- Still open for Phase 6: same tasks visible on laptop and iPhone.
- Noticed: the app and notification icons are still the old blue "JS", not the new cyan theme.
- Replaced the blue "JS" icons and favicon with the cyan orb; manifest and offline page colors match
  the theme; shell cache bumped to v2. 145 tests and build pass; not yet seen on a device.

## 2026-12-07 -- Phase 7b: voice commands (branch phase-7b-voice)

Decisions (docs/decisions/0004): transcripts may use the free tier; API keys pulled forward from
Phase 8 (both chosen by the user).

Built:
- Migration 0004: `assistant_messages`, `idempotency_keys` (RLS on, no policies).
- `voice_intent` task and prompt; intent to task-service mapping; undo for 10 minutes; rule-based
  fallback; duplicate protection (FR-IDEM) for `/assistant/message`.
- `POST /assistant/message`, `/assistant/undo/{id}`, `GET /assistant/messages`; API keys
  (create, list, revoke), scope `assistant:write`, 30 requests a minute per key.
- Dashboard "Ask Jr Sanzy" card (text, mic, spoken reply, undo); Settings voice picker and keys.
- Siri Shortcut steps in README.

Verified: ruff, mypy, 426 backend tests; eslint, tsc, 149 frontend tests, build. Four made-up
commands on real Gemini against the test database (after improving task matching).
NOT verified: signed-in screens in a browser, speech recognition on the iPhone, the Siri Shortcut.
Migration 0004 applied on Supabase before the merge to main (2026-12-07).

Done when:
- [ ] "Hey Siri, Jr Sanzy" adds a high priority task and Siri confirms it.
- [ ] "What's on today?" gets a spoken one- or two-sentence answer (text reply verified; speech not).
- [x] Undo removes the last added task (tested).
- [x] With AI blocked, "add task buy milk" works through the rule-based parser (tested).

## 2026-12-07 -- Phase 8: food logging (branch phase-8-food)

Decisions: new packages python-multipart, pillow, pillow-heif (approved by the user). Food photos
use the free tier (not marked sensitive, FR-FOOD-3). A photo with no food saves nothing.

Built:
- Migration 0005: `food_logs` (RLS on, no policies).
- `/food` endpoints (photo, manual, list, summary, edit, delete); photo checks and downscaling;
  duplicate protection (FR-IDEM-1..3); API key scope `food:write`.
- `GET/PATCH /settings` for nutrition targets; food by voice with undo (FR-VOICE-9).
- Food page, dashboard "Food today", Settings targets and key type; Shortcut steps in README.

Verified: ruff, mypy, 443 backend tests; eslint, tsc, 151 frontend tests, build; on real Gemini a
typed meal and a drawn picture of an egg (not a real food photo). NOT verified: signed-in
screens in a browser, the iPhone Shortcut. Migration 0005 applied on Supabase before the merge.

Done when:
- [ ] Photo from the iPhone Shortcut returns a summary and appears on the dashboard.
- [x] Manual entry, edit and delete work (tested, not seen in a browser).
- [x] A revoked API key gets 401 (tested).

## 2026-12-07 -- Phase 9: Gmail triage and decision centre (branch phase-9-gmail)

Decisions (chosen by the user): add only `cryptography` and call Google with httpx instead of the
Google client libraries in PRD 3.1; keep job alerts as the only email a free tier may see.

Built:
- Migration 0006: `integration_tokens`, `decisions`, `email_items`, `job_runs` (RLS on).
- Gmail connect, callback, disconnect; encrypted tokens; sync with filter and dedupe; triage via
  the router with rule scoring; decisions with approve, edit, reject, expire.
- Jobs `email-sync` and `decisions-expire` with `.github/workflows/jobs.yml`; push notices held
  during quiet hours; old snippets cleared during sync (FR-EMAIL-11).
- Decisions and Inbox pages, Gmail and Job search settings, dashboard decisions and banner.
- Fixed: httpx logged full request URLs, which would have put Gmail searches in the server logs.

Verified: ruff, mypy, backend and frontend tests, build; all Google calls are faked.
NOT verified: a real Google sign-in or mailbox, signed-in screens in a browser, the cron schedule.
Migration 0006 applied on Supabase before the merge. Google Cloud setup is the user's step (README).

Done when:
- [ ] A real job email becomes a pending decision; approving creates a task (faked Google only).
- [x] Rejected items are stored with user_label = rejected (tested).
- [x] With budget 0, only job-alert emails reach a free tier (tested).
- [x] Expired refresh token marks needs_reconnect and shows a banner (state tested).

## 2026-12-07 -- Phases 10 and 11: wake, briefing, greeting, history, hardening (branch phase-10-briefing)

Built: migration 0007 (wake_events, briefings, RLS on); wake rules, daily briefing with rule-based
fallback, voice briefing commands; `desktop/` greeter; briefing-fallback and retention-cleanup jobs;
History page; profile, wake and quiet-hour settings; data export and deletion; Dependabot; README.

Verified: backend ruff, mypy and 472 tests; frontend lint, tsc, 157 tests and build.
Not verified: the PowerShell scripts (not run or syntax-checked; the check was blocked by the
permission classifier); signed-in screens in a browser; migration 0007 on Supabase; coverage figure.

Decisions:
- Briefing generation is not cancelled at the 20 s greeting limit, so usage is always recorded.
- Email-sourced task titles are replaced in the AI briefing prompt (rule 7).

Done when, Phase 10: wake rules, the 5 a.m. case, the fallback briefing and the once-a-day greeting
are covered by tests; Sleep Focus off on a real phone and the laptop cases are not yet checked.
Done when, Phase 11: not met -- section 1.5 metrics need two weeks of use; screenshots and demo
video are missing; no full secrets scan of history.

Gaps and blockers:
- The "AI budget reached" push is not held during quiet hours (FR-NOTIF-5).
- SEC-9 names slowapi; the existing in-memory limiter is used instead. No gitleaks hook.
  Both need approval as new dependencies.

Migration 0007 applied on Supabase (RLS on, no policies, verified) and the branch merged into main on 2026-12-07, with the user's OK.
