# Vercel + Render + Neon deployment runbook

Prepared 28 November 2026. Task 5A prepared source/configuration; Task 5B has now
verified the Neon database setup recorded below. Render and Vercel have not been
deployed. Keep the existing local `backend/.env` unchanged.

## Verified Neon setup (Task 5B)

The selected existing Neon project was verified as PostgreSQL 17 in Singapore
(`aws-ap-southeast-1`), with its existing default `production` branch. Neon CLI
9.10.0 was installed globally and authenticated. No new project, compute upgrade,
paid plan, Neon Auth, Data API, Functions, Storage or AI Gateway was provisioned.
The reviewed PostgreSQL-only `neon deploy` plan was a no-op. It was applied with
`--no-env-pull`; default `neondb` and the local PostgreSQL database were untouched.

- Created the new dedicated `salonpulse_prod` database and ran the prepared SQL
  bootstrap for `salonpulse_migrator` and `salonpulse_runtime`.
- Initialized independent strong role passwords without password literals in
  source, visible terminal output or command arguments. Neon's CLI cannot reset
  a SQL-created role's password while it is initially empty; initialization used
  server-generated random values over the verified TLS connection.
- Applied all existing migrations with the guarded migration runner, starting
  from the verified empty schema. Current head: `795150f8a1a2`; no schema drift.
- Verified nine application tables, 32 checks, 17 foreign keys, nine uniqueness
  constraints, 20 explicit indexes and the enabled immutable audit trigger.
- Verified the actual runtime/migrator login flags, ownership and grants. Live
  permission probes reject runtime DDL, receipt updates and audit deletions.
- Passed 116 cloud checks through real runtime-role connections, including
  two-tenant API workflows, authorization, snapshots, booking conflicts, partial/
  full payments, idempotent retries, recovery intents, audit and reconciliation.
  Request sessions used savepoints inside an outer rollback-only transaction;
  all temporary records, including immutable audit rows, were rolled back.
- Both real HTTP health endpoints passed against Neon in an ephemeral local
  FastAPI process. All nine cloud application tables remain empty.
- Frontend: 105 tests, TypeScript, deployment checks and production build passed
  using the documented public HTTPS verification origin; no frontend deployment.

Setup was isolated under the Git-ignored `.neon-setup/` directory because `init`
can create configuration/dependencies and pull environment files. The private
`cloud/` child directory has inheritance disabled and access limited to the
normal Windows account. No cloud value was written to `backend/.env`, which was
verified byte-for-byte unchanged. Only safe documentation/ignore changes belong
in Git; do not commit the setup directory, account profiles or credentials.

Private files for the next deployment step (open locally; never paste into chat):

| Private path under `.neon-setup/cloud/` | Purpose |
| --- | --- |
| `.env.migration` | Windows operator's direct migration-role URL and target identity |
| `.env.runtime` | Windows cloud-verification runtime URL and target identity |
| `.env.runtime.render` | Runtime database values with Render's Linux CA path; still needs the other production settings |
| `trusted-roots.pem` | Public CA roots exported from the Windows trust store for verified local TLS |

Client TLS was verified with libpq's encrypted-socket state and `verify-full`.
PostgreSQL-side `pg_stat_ssl` describes Neon's proxy-to-compute leg and is not
proof of the application's client-to-proxy TLS. Do not weaken certificate or
hostname verification to accommodate that distinction.

The remaining sections describe fresh setup/release operations. **Do not rerun
the empty-database bootstrap against this already-migrated database.** Configure
Render/Vercel only in a separately authorized task, after real domains, ingress
trust, production JWT settings, provider capacity and backup policy are reviewed.

## Release topology and account decisions

- Vercel hosts only `frontend/dist`, with Node 24.x and the committed npm lockfile.
- Render runs one Python 3.13.17 process from `backend/`, behind its TLS ingress.
- Neon PostgreSQL 17 holds a new dedicated `salonpulse_prod` database. Choose a
  region close to Render and benchmark latency from Pakistan before launch.
- Choose the real frontend/API domains and create the projects with your own
  accounts. Review plan/billing, backup/PITR retention, resource limits and region
  availability first. Nothing in this task authorizes a paid subscription.

The Render Blueprint is `render.yaml` (JSON syntax, a valid YAML subset). It
explicitly selects the free plan and disables automatic deploys. Free-tier sleep,
capacity and availability are unsuitable assumptions for a commercial launch;
choosing a paid plan is a separate owner decision. The Blueprint contains no
Neon provisioning, automatic migrations or shared migration credentials.

## 1. Neon: dedicated database and limited roles

1. In Neon, select/create the intended project and production branch, PostgreSQL
   17, then create an **empty dedicated database named `salonpulse_prod`**, owned
   by the project administrator. Do not import the local development database.
2. Obtain its **direct** endpoint hostname from Connection Details; do not use the
   `-pooler` hostname with this release configuration. Record the endpoint and
   branch privately, and verify the database/role selection before any command.
3. Connect as the project administrator using `psql` and an interactive password
   prompt. Configure a trusted CA bundle and `PGSSLMODE=verify-full`. Do not put a
   password or connection URL in shell arguments, SQL editor history or chat.

Example PowerShell (replace public host and CA path; passwords are prompted):

```powershell
$env:PGHOST = 'ep-REPLACE.REGION.aws.neon.tech'
$env:PGPORT = '5432'
$env:PGDATABASE = 'salonpulse_prod'
$env:PGUSER = 'YOUR_NEON_ADMIN_ROLE'
$env:PGSSLMODE = 'verify-full'
$env:PGSSLROOTCERT = 'C:\PRIVATE\trusted-ca-bundle.pem'
& 'D:\PostgreSQL\17\bin\psql.exe' -X -W
```

Inside this private interactive session, from the repository's backend directory:

```text
\set ON_ERROR_STOP on
\conninfo
\i scripts/neon-bootstrap.sql
\password salonpulse_migrator
\password salonpulse_runtime
\q
```

Use independent password-manager-generated random passwords (at least 24 random
bytes encoded safely), saved only in private secret stores. The bootstrap script
contains no passwords. It refuses the wrong database, existing public tables,
elevated existing roles or role memberships. Do not bypass those guards. It can
be repeated only before application tables exist; later grants are managed by
the migration runner. No production role SQL is executed against the local DB.

Create these roles **with the SQL script**, not the Neon Console's default role
creation: console/API-created roles can inherit `neon_superuser`. SQL-created
roles start with limited privileges. See [Neon roles](https://neon.com/docs/manage/roles).

| Role | Purpose and permissions |
| --- | --- |
| `salonpulse_migrator` | LOGIN, owns application tables/functions, CREATE in public schema; no superuser, CREATEDB, CREATEROLE, replication, bypass-RLS or inherited role memberships |
| `salonpulse_runtime` | LOGIN, CONNECT/USAGE; CRUD on operational tables; SELECT/INSERT only on payments and audit logs; SELECT only on alembic_version; no DDL, TEMP, TRUNCATE, REFERENCES, TRIGGER or owner membership |

UUID keys need no sequence grants. Default PUBLIC table/function grants are
revoked. New tables need an explicit reviewed runtime grant. The append-only
audit trigger stays enabled; runtime cannot own/replace it or delete receipts.
The migrator remains a privileged release identity and must never be given to
the running API. Runtime is still shared across tenants: application filters and
composite foreign keys provide tenant isolation; PostgreSQL RLS is not implemented.

## 2. Separate migration operator

Use a trusted release machine/job, separate from Render's runtime environment.
Use this exact commit and its pinned backend requirements. Copy
`backend/.env.migration.example` to a **private ignored** file outside source,
for example `C:\PRIVATE\salonpulse.env`. Never copy over `backend/.env`.
Set these privately:

| Setting | Value |
| --- | --- |
| `MIGRATION_DATABASE_URL` | `postgresql+psycopg` URL for **salonpulse_migrator**, direct Neon host, `salonpulse_prod`, `sslmode=verify-full` and `sslrootcert` pointing at the release machine's trusted PEM CA bundle |
| `DEPLOY_DATABASE_HOST` | Exact direct Neon endpoint hostname |
| `DEPLOY_DATABASE_NAME` | `salonpulse_prod` |

URL-encode the password and CA path query value privately. Never paste the real
URL into command arguments, logs, issue reports or frontend variables. The
migration runner does not load the local `.env` and needs no JWT secret. Restrict
the private file to your OS account and exclude it from sync/backup tooling that
does not protect secrets. Do not run from an untrusted pull request or preview.

Review the migration history and SQL before release; take a verified provider
backup/PITR checkpoint or isolated Neon branch and rehearse restoration. Current
head is `795150f8a1a2`. First release on the new empty database:

```powershell
Set-Location 'D:\PROJECTS\Portfolio Projects\salonpulse\backend'
.\.venv\Scripts\python.exe -B -m app.deployment migrate --env-file 'C:\PRIVATE\salonpulse.env' --expected-revision empty
```

For later releases, replace `empty` with the **verified currently applied revision**
from the production database. The runner verifies exact Neon host/database/user,
TLS and non-elevated role, uses NullPool, acquires a transaction advisory lock,
checks the expected revision, upgrades to this checkout's head, and grants reviewed
runtime privileges in the same transaction. Lock timeout is 5 seconds; statement
timeout is 60 seconds. A fresh read-only Alembic comparison follows. Failures print
only a safe message and exit nonzero. If the final comparison fails after commit,
do not start/promote the API; inspect privately and fix forward. No automatic
downgrade, reset, stamp or destructive cleanup is provided.

This command is intentionally **not** the Render build/start command. Do not add
`MIGRATION_DATABASE_URL` to the web service, and do not run upgrades as runtime.
Render pre-deploy commands require an eligible paid service; using one would also
make its environment available to the runtime unless separately isolated. A
separate protected release job/operator is the chosen boundary here. See
[Render deploy lifecycle](https://render.com/docs/deploys).

## 3. Render backend

For the current Free-only backend deployment, follow the concise
[Render dashboard checklist](render-free.md), including the pinned public-ingress
contract and shared authentication limits. The Blueprint now pins Singapore to match Neon.

1. Connect GitHub `Py-saqlain/salonpulse`, branch `main`. Review `render.yaml`
   before creating a Blueprint; leave automatic deployment off.
2. Root Directory: `backend`. Python: `3.13.17`. Build command:
   `python -m pip install -r requirements.txt && python -m pip check`.
3. Start command:
   `python -m app.deployment check-runtime && python -m app.serve --host 0.0.0.0 --port $PORT`.
   Render expands `$PORT` in its Linux shell; do not use PowerShell syntax there.
4. Set the following dashboard environment variables. Values ending `.example`
   are public placeholders and must be replaced with your real hosts.

| Variable | Required production value |
| --- | --- |
| `APP_ENV` | `production` |
| `SALONPULSE_DEBUG` | `false` |
| `HTTPS_ONLY` | `true` |
| `DOCS_ENABLED` | `false` |
| `DATABASE_URL` | Secret runtime URL, user **salonpulse_runtime**, direct Neon host, database `salonpulse_prod`, `sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca-certificates.crt` |
| `DEPLOY_DATABASE_HOST` | Exact direct Neon hostname matching DATABASE_URL |
| `DEPLOY_DATABASE_NAME` | `salonpulse_prod` |
| `JWT_SECRET_KEY` | Independent cryptographically random secret, at least 32 bytes; generate/store privately |
| `JWT_ISSUER` | Canonical API HTTPS origin, e.g. `https://api.salon.example` |
| `JWT_AUDIENCE` | `salonpulse-web` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` |
| `CORS_ORIGINS` | JSON array of exact frontend origins, e.g. `["https://salon.example"]` |
| `TRUSTED_HOSTS` | Derived from validated Render metadata in `render_free`; exact configured hosts in `explicit` mode |
| `TRUSTED_PROXIES` | `[]` in pinned Render Free mode; otherwise independently verified peers |
| `PYTHONDONTWRITEBYTECODE` | `1` |
| `PYTHON_VERSION` | `3.13.17` |

Optional security tunables retain safe production defaults: `LOGIN_RATE_LIMIT=10`,
`LOGIN_RATE_WINDOW_SECONDS=60`, `REGISTRATION_RATE_LIMIT=5`,
`REGISTRATION_RATE_WINDOW_SECONDS=3600`, `RATE_LIMIT_MAX_CLIENTS=10000`,
`AUTH_MAX_BODY_BYTES=16384`. `APP_NAME` defaults to `SalonPulse API`.

The launch preflight checks the role's actual privileges/table ownership and exact
migration head read-only. It fails closed for invalid transport configuration,
incorrect endpoints, a pooled endpoint, owner/admin credentials or unexpected
runtime grants. It never prints URLs/passwords or changes schema at startup.

### Render Free ingress

Use the pinned public-only `render_free` transport mode described in
[the Render checklist](render-free.md#secure-render-free-ingress). It ignores all
forwarded headers and uses aggregate authentication limits, with no guessed proxy
addresses. `HTTPS_ONLY` remains enabled. This mode is restricted to Free public
services; review the trust boundary before changing instance plans or ingress.
The default `explicit` mode still requires independently verified proxy peers.


### Pooling

This release uses the direct Neon endpoint with the existing SQLAlchemy QueuePool:
5 persistent + 5 overflow connections, pre-ping, 5-second connection/pool/statement
timeouts and 1,800-second recycling. One API process is fixed. Budget at least
10 connections per overlapping instance during deploys, plus operator/provider
connections. Measure Neon wake-up/region latency and choose capacity before launch.

Do not switch this configuration to Neon's `-pooler` endpoint: transaction pooling
does not preserve arbitrary session state, while this application sets a session
statement timeout at connect. Supporting that mode needs a separately tested
transaction-local timeout strategy. Migration/backup connections always use direct
endpoints. See [Neon pooling guidance](https://neon.com/docs/connect/connection-pooling).

## 4. Vercel frontend

1. Import the same GitHub repo; set **Root Directory `frontend`**, Framework Vite,
   Node **24.x**, install `npm ci`, output `dist`. The checked-in `vercel.json`
   supplies the build command: `node scripts/check-deployment.mjs && npm run build`.
2. Set production `VITE_API_BASE_URL` to the real Render/custom HTTPS API origin.
   Set it separately for any staging environment. No backend/database/JWT secret
   belongs in Vercel build variables or `VITE_*`.
3. The CSP `connect-src` is pinned to `https://salonpulse-api.onrender.com`.
   Keep it aligned with VITE_API_BASE_URL if the API origin changes. The
   deployment validator rejects mismatches and insecure script/frame policies.
4. Add/verify the frontend custom domain and HTTPS certificate. Set that exact
   origin in backend CORS; API hosts go in backend TRUSTED_HOSTS, not CORS.
5. Deploy the production build, then verify browser login and a normal workflow.
   Vercel project Root Directory is a dashboard setting, not a vercel.json field;
   see [Vercel monorepos](https://vercel.com/docs/monorepos) and
   [configuration](https://vercel.com/docs/project-configuration/vercel-json).

Headers enforce nosniff, frame denial, no-referrer, restricted device permissions,
HSTS and CSP with only the selected API allowed for cross-origin connections.
HTML revalidates; hashed assets are immutable. The app uses hash navigation, so
no blanket SPA rewrite hides missing assets. CSP has no unsafe-inline/unsafe-eval.
Test charts/forms under the actual headers; do not broaden CSP to bypass errors.
Keep platform toolbar/script injection disabled for production if it conflicts.

Untrusted PR previews must never receive production secrets/API access. Use a
separate staging Neon branch/database, backend and exact preview origin for
approved integration previews; do not wildcard all `*.vercel.app` in CORS/CSP.
Deploying a frontend preview alone does not isolate its backend data.

## 5. Release checks and recovery

Before promoting: verify migration result, runtime preflight, actual HTTPS health
responses, frontend security/cache headers, CORS/hosts, authentication, one-owner/
staff permissions and tenant isolation in an isolated staging environment. Never
seed production just to run the local destructive disposable-schema harness.
The local DB tests deliberately refuse hosted database targets.

```powershell
Set-Location 'D:\PROJECTS\Portfolio Projects\salonpulse\backend'
$env:SALONPULSE_DEBUG = 'false'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:SALONPULSE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m alembic check
Set-Location '..\frontend'
npm.cmd test
$env:VITE_API_BASE_URL = 'https://api.salon.example' # use the matching real origin for deployment
node scripts/check-deployment.mjs
npm.cmd run build
```

These are local tests; use private hosted configuration only for the guarded
release commands above. After hosting setup, public-only probes can use:

```powershell
Invoke-WebRequest 'https://api.salon.example/health'
Invoke-WebRequest 'https://api.salon.example/health/db'
Invoke-WebRequest 'https://salon.example/'
```

For an application regression, roll back frontend/API artifacts only when they
are compatible with the already-applied schema. Fix migrations forward; do not
automatically downgrade financial/audit data. Establish backup restoration drills,
restricted monitoring access, alerting, a shared edge rate limiter and Argon2-aware
resource budgets before commercial traffic. Per-process rate limits reset on
restart and do not protect multiple replicas; free-tier resource caps and sleeping
services are not a production SLA. Local validation cannot certify managed TLS,
provider IAM, actual proxy trust, real CA paths, backups or deployed browser behavior.

Remaining setup needs Render/Vercel account access, hosting plan/capacity review,
real domains and DNS, verified Render ingress trust, production JWT configuration,
backup policy and a protected migration operator. Neon bootstrap is complete as
recorded above; do not repeat it on the migrated database.

## Task 5A local verification (before Neon provisioning)

- 247 backend tests and 105 frontend tests passed, including deployment target,
  role-policy, revision, redaction, secret-separation and CSP regression tests.
- TypeScript, guarded production build and deployment configuration checks passed
  with the public HTTPS example origin. No new package was installed.
- An additional 64 live HTTP payment checks passed using disposable local schemas.
- `pip check` and Alembic comparison passed; local revision remains
  `795150f8a1a2`. Both local health endpoints returned HTTP 200.
- All nine local application tables remain empty and no disposable schemas remain.
- Source/build review found no new secrets; private `.env` is ignored/untracked.

At the Task 5A boundary, role policies and the migration operator had only been
tested with mocks/guards; no role scripts had been applied. Task 5B subsequently
verified Neon as recorded at the top of this document. Render/Vercel deployment,
At that historical preparation stage, managed TLS/ingress and hosted browser
checks were still pending; the later Vercel and Day 10 sections record completion.
No Render Blueprint
or Vercel deployment has been submitted to a hosting account.

## Vercel Hobby portfolio deployment

This deployment is a personal, noncommercial portfolio demonstration on Hobby.
No Pro trial, paid add-ons, database, storage, functions or custom-domain purchase
is required. The backend remains the existing Render Free service and Neon setup.
The frontend contains only the public API URL; database and JWT secrets never
belong in Vercel or any VITE_* variable.

Before this deployment both public Render endpoints `/health` and `/health/db`
returned HTTP 200 with `{"status":"ok"}`. A temporary live registration/login
confirmed that the Render-issued JWT verifies with the previously rotated private
production key. Profile/business requests passed and the exact temporary account
and business were removed. Existing records and credentials were preserved.

Frontend configuration is Vite, Node 24.x, root directory frontend, npm ci,
output dist, and build command from frontend/vercel.json. Set production
VITE_API_BASE_URL=https://salonpulse-api.onrender.com. CSP is pinned to that exact
HTTPS API origin with no unsafe-inline, unsafe-eval or wildcard connections.
Hash navigation requires no blanket rewrite. All 105 frontend tests, TypeScript,
production build and deployment-policy validation passed with the live API origin.

CLI: `npx --yes vercel@68.0.0`. Authenticate with `vercel login` in the user's
browser if needed; never paste an API token or credentials into chat. Inspect
existing projects and the selected account's plan before linking/creating a
project. Use only a Hobby scope and preserve existing projects. A frontend-only
CLI upload must run from frontend/ so backend and private Neon files are excluded.
After linking, set the public production API variable and deploy with --prod.
Do not enable paid features or accept a Pro trial.

After obtaining the stable production URL, add its exact HTTPS origin to Render
CORS_ORIGINS as a JSON array and Save and deploy. No trailing slash or wildcard
vercel.app origin. Retain any other explicitly approved origins only if needed.
CORS is a manual Render dashboard step; a successful static deployment alone does
not prove browser authentication works. Verify preflight headers, login rendering,
security/cache headers, asset loading and backend health after that update.
Vercel's own dashboard authentication is separate from application login.

Production frontend: **https://salonpulse-omega.vercel.app**.
Vercel scope: `saqlainrashid350-1533s-projects`, verified plan **Hobby**.
Project: `salonpulse`; the four pre-existing projects were left unchanged.
Node is 24.x, Git repository is Py-saqlain/salonpulse, root directory frontend.
Only VITE_API_BASE_URL was added as a public production configuration value.
Project-level Vercel authentication protection is disabled for the public demo;
SalonPulse's own authentication remains enforced by FastAPI.

The user applied and confirmed this exact Render setting:
`CORS_ORIGINS=["https://salonpulse-api.onrender.com","https://salonpulse-omega.vercel.app"]`.
GET and login OPTIONS responses allow the exact frontend origin. Do not add
Vercel preview origins or wildcard access. Keep HTTPS_ONLY=true and existing
proxy/security settings. No migration or credential changes were required.

CLI 68.0.0 was run through npx using existing authentication. Link the project
from frontend/ if needed, then retain local ignored .vercel/project.json metadata
at the repository root for root-directory CLI deployments. For this already-linked
checkout, deploy from the repository root with:

```powershell
npx --yes vercel@68.0.0 deploy --prod --yes --scope saqlainrashid350-1533s-projects --logs
```

The root .vercelignore excludes backend, operator files, dotenv files, tests,
node_modules and build artifacts. An initial upload using an all-files negation
allowlist omitted the frontend directory; explicit exclusions fixed it. Remote
npm ci, deployment-policy validation, TypeScript and Vite builds passed. A local
favicon was added to eliminate browser 404s without relaxing CSP. No paid add-ons,
functions, storage, database, domain purchase or Pro trial were provisioned.

Public HTTPS smoke checks confirm HTTP 200, nosniff, frame denial, HSTS, exact API
CSP, immutable hashed assets, desktop/mobile auth rendering and registration
navigation. Mobile viewport 390px has no horizontal overflow. Required scripts
and styles have no CSP violations. A Chrome-only HTTP/2 timeout was isolated by
activating the page and using HTTP/1.1 with normal certificate verification;
application security and network responses were not mocked or bypassed.


Final live browser authentication passed on the production alias: registration,
login, profile/business/workspace access, logout and login again. A fresh document
requires login because JWTs stay in memory; no JWT was found in localStorage.
There were zero console errors/CSP violations after the favicon fix. In-flight
workspace reads were cancelled as expected during logout/refresh. The temporary
browser-test owner and business were removed with identity-checked cleanup; no
existing records were deleted. All 105 frontend tests, TypeScript, production
build, hosted npm audit (zero findings) and deployment-policy checks passed.
Both backend health endpoints remain mandatory public release checks. Render
Free can sleep and the conservative shared auth limits still apply; Hobby/Free
hosting provides a portfolio preview rather than a commercial availability SLA.


## Day 10 MVP release and demonstration data

The final screenshots, acceptance evidence and commercial prerequisites are in
release-verification.md, demo-guide.md and production-readiness.md. The additive
operator fixture tool creates only a labelled synthetic tenant with privately
generated owner/staff logins. Never import real contacts or publish that manifest.
Its matching state is required for a repeat run; edits/history are preserved.

No new database migration is required for Day 10. Revision remains 795150f8a1a2.
Local regressions use rollbacks/disposable marked schemas, never hosted tables.
The intentional demo payment/audit history remains; the isolation probe is cleaned.
The UI now allows slow public auth requests up to 65 seconds, displays wake-up
feedback after four seconds and reports bounded Retry-After values without
automatically replaying a mutation. Existing HTTPS/CORS/CSP/secret boundaries stay.

A frontend source push triggers the existing Vercel project build. Backend demo
operator modules do not add routes or require a web-process migration. Render
auto-deploy remains manual; no dashboard/security changes are required by this
release. The tag v1.0.0-mvp marks the verified portfolio MVP, not commercial approval.
