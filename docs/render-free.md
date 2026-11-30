# Render Free backend setup

Prepared 29 November 2026 from commit `46ef7d3`. Neon is already migrated to
`795150f8a1a2`. This step does not create a database, run migrations, deploy Vercel,
or change local development credentials.

## Dashboard settings

Sign in at https://dashboard.render.com with your own account. Connect GitHub
only to the repository needed for this service. Select **New > Web Service** and
`Py-saqlain/salonpulse` (or review the existing `render.yaml` as a Blueprint).

| Setting | Exact value |
| --- | --- |
| Service type | Web Service |
| Name | `salonpulse-api` or an available name |
| Branch | `main` |
| Runtime / Language | Python 3 |
| Root Directory | `backend` |
| Region | Singapore |
| Instance Type | **Free** |
| Instances | 1 |
| Auto-Deploy | Off / manual deployments |
| Build Command | `python -m pip install -r requirements.txt && python -m pip check` |
| Start Command | `python -m app.deployment check-runtime && python -m app.serve --host 0.0.0.0 --port $PORT` |
| Pre-Deploy Command | Empty |
| Health Check Path | Empty initially: Render's default TCP check |
| Persistent disks / extra databases / jobs | None |

Render expands `$PORT` in its Linux shell; it supplies the port automatically.
Do not set PowerShell syntax, use `--reload`, enable Uvicorn proxy rewriting, or
add `alembic upgrade` to these commands. The start preflight checks real database
permissions and the migration head read-only before opening the listening port.

Singapore matches the existing Neon region. Render cannot change an existing
service's region in place. If a service already exists elsewhere, do not delete
it automatically; review creating a replacement Free service first.

Sources: [Render regions](https://render.com/docs/regions),
[Blueprint fields](https://render.com/docs/blueprint-spec),
[Web Services](https://render.com/docs/web-services).

## Private environment values

Open `.neon-setup/cloud/.env.runtime.render` locally in your editor. It contains
the verified **runtime** credentials and Linux CA path, not the migration role.
Copy values only into Render's Environment panel, never chat, screenshots, a
terminal command or Git. Render supports importing a private dotenv file; the
private file has now been extended with production defaults and an independent
JWT secret. The real API host/origin and pinned Render service identity are required
in the dashboard; importing the file alone is not a complete configuration.

A missing production JWT secret was generated privately using at least 32
cryptographically random bytes. Reuse the same production secret across restarts;
do not regenerate it on startup or copy the development JWT key. If an existing
deployed service already has its own production key, retain that key unless a
rotation is intentional. Keep a protected backup.

Let `API_ORIGIN` below mean the service's actual public HTTPS origin, such as
`https://YOUR-SERVICE.onrender.com`, and `API_HOST` its hostname without a scheme
or slash. These two labels are explanatory, not environment variable names.

| Environment variable | Value/source |
| --- | --- |
| `PYTHON_VERSION` | `3.13.17` |
| `PYTHONDONTWRITEBYTECODE` | `1` |
| `APP_ENV` | `production` |
| `SALONPULSE_DEBUG` | `false` |
| `HTTPS_ONLY` | `true` |
| `DOCS_ENABLED` | `false` |
| `DATABASE_URL` | Secret value from the private Render runtime file |
| `DEPLOY_DATABASE_HOST` | Value from the same private file |
| `DEPLOY_DATABASE_NAME` | `salonpulse_prod` |
| `JWT_SECRET_KEY` | Independent production secret from the private file; retain any already-deployed production key |
| `JWT_ISSUER` | Actual `API_ORIGIN` |
| `JWT_AUDIENCE` | `salonpulse-web` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` |
| `TRUSTED_HOSTS` | Omit in `render_free` mode; derived from validated Render metadata |
| `CORS_ORIGINS` | JSON array of approved exact HTTPS frontend origins; see backend-only stage below |
| `TRUSTED_PROXIES` | `[]`; never guess ingress CIDRs |
| `PROXY_MODE` | `render_free` |
| `RENDER_PUBLIC_INGRESS_ONLY` | `true`, only while the service uses the Free public-ingress-only topology |
| `EXPECTED_RENDER_SERVICE_ID` | `srv-dc5qrfm1egvs73cv593g` for the existing service |

`APP_NAME` is optional and defaults to `SalonPulse API`. Authentication limits
default to 10 logins/minute, 5 registrations/hour, 10,000 tracked client buckets
and a 16-KiB authentication body limit. Optional override names are
`LOGIN_RATE_LIMIT`, `LOGIN_RATE_WINDOW_SECONDS`, `REGISTRATION_RATE_LIMIT`,
`REGISTRATION_RATE_WINDOW_SECONDS`, `RATE_LIMIT_MAX_CLIENTS`, `AUTH_MAX_BODY_BYTES`.

Never add `MIGRATION_DATABASE_URL`, administrator credentials or any `VITE_*`
variable to the backend service. Do not import `backend/.env` or the Windows
runtime URL: the latter points to a Windows CA file. Render needs
`sslmode=verify-full` and `/etc/ssl/certs/ca-certificates.crt`, already encoded in
the private Render database value. Retain the direct Neon endpoint; the existing
SQLAlchemy pool is bounded at 5 persistent + 5 overflow connections per process.

Before Vercel exists, an exact API self-origin can be used as the temporary CORS
allowlist, e.g. `["https://YOUR-SERVICE.onrender.com"]`. This satisfies the secure
origin contract without allowing an unrelated browser frontend. The allowed
hostname is derived from Render in `render_free` mode. Replace public origin
examples with the assigned real hostname. Later explicitly approve the
actual Vercel/custom frontend origin; never allow all `*.vercel.app`, localhost,
plain HTTP or `*` in production. CORS is not authentication.

Choose **Save only** while configuring environment values. Do not promote the
application until the pinned ingress contract and all settings are complete. If service creation
automatically starts an initial deploy, a missing-setting preflight failure is
expected; keep the guard and finish configuration before redeploying.

## Secure Render Free ingress

Set `PROXY_MODE=render_free`, `RENDER_PUBLIC_INGRESS_ONLY=true`,
`EXPECTED_RENDER_SERVICE_ID=srv-dc5qrfm1egvs73cv593g` and `TRUSTED_PROXIES=[]`.
The application checks these against Render's automatically supplied `RENDER`,
`RENDER_SERVICE_ID`, `RENDER_EXTERNAL_HOSTNAME` and `RENDER_EXTERNAL_URL`.
Do not manually fabricate or override these provider variables. After validating
platform/service identity and the HTTPS origin, the application derives its only
allowed hostname from `RENDER_EXTERNAL_HOSTNAME`. A stale copied TRUSTED_HOSTS
list cannot override that host. Keep `HTTPS_ONLY=true`. Custom API domains need
a separately reviewed explicit ingress configuration; they are not added here.

Render redirects public HTTP to HTTPS and terminates TLS before forwarding HTTP
into the container. Its Free services cannot receive private-network traffic.
This explicit topology contract allows the application to use the fixed HTTPS
public origin without trusting any request's forwarded scheme or client address.
All forwarded headers are ignored and removed. Uvicorn proxy rewriting remains
disabled. No wildcard or guessed network is trusted. Sources:
[Render ingress](https://render.com/docs/web-services#connecting-from-the-public-internet),
[Free private-network restriction](https://render.com/docs/free),
[platform identity variables](https://render.com/docs/environment-variables).

Authentication uses a **shared service-wide bucket**: by default 10 login attempts
per minute and 5 registrations per hour across all visitors. Rotating spoofed
forwarded addresses cannot evade it. This conservative choice permits one visitor
to exhaust the shared budget; limits reset on process restart and are not durable.
Keep one process/instance. Do not raise limits merely to bypass a failed test.
Per-client distributed limits require a separately authenticated ingress boundary.

This mode is only valid for the documented Free topology. Before upgrading the
instance, enabling private ingress or adding a different proxy, switch to explicit
verified peer trust or design an authenticated boundary. The acknowledgement is an
operator assertion, not automatic proof of the paid/free plan. Platform metadata
checks prevent accidental use outside the pinned Render service; environment
administrators remain trusted. Direct container HTTP outside this topology must
use the default `explicit` mode, which still rejects insecure HTTP.

Startup exits 78 with safe diagnostic codes for settings fields/policies, proxy
configuration, target/TLS policy, missing CA file, database authentication,
permissions/schema and migration-head mismatch. It never prints exception text,
connection URLs, passwords or JWTs. The historical logs contain only a generic
failure, so they cannot prove which remote environment value failed. The prepared
empty proxy list reproduces the old preflight failure before any database query.

Keep the default TCP health probe. After deployment independently verify public
HTTPS `/health` and `/health/db`; both must return 200. No special HTTP exemption
is added for probes.

## Deploy and verify after the release gate

1. Confirm the Free instance, Singapore region, manual deployment, runtime URL
   and all required variables. No migration or administrator credential belongs
   on the service. No paid resources should be created.
2. Select **Manual Deploy > Deploy latest commit** after the reviewed source is
   available on GitHub. Inspect build/start logs without sharing environment
   dumps. Never run `env`, print URLs/tokens, or enable request/SQL debug logs.
3. Check the real public HTTPS `/health` and `/health/db`: both must return
   HTTP 200 with `{"status":"ok"}`. Verify HSTS, no-store, nosniff, frame denial,
   exact allowed/disallowed CORS, invalid-host rejection and spoofed forwarding
   resistance. Production `/docs` and `/openapi.json` should remain disabled.
4. Keep any state-changing smoke tests rollback-only or in an isolated staging
   environment; do not leave sample accounts, receipts or immutable audit rows.
5. Retain migration head `795150f8a1a2`. Fix future migrations forward through the
   separate guarded operator, never through the runtime role or web-service boot.

Free services sleep after idle periods, can restart, have quotas and lack shell
access, one-off jobs and persistent disks. Avoid uptime pings that consume the
free allowance. Check workspace billing/usage and do not approve paid add-ons or
plan upgrades; if a setup step requires paid resources, stop. Managed TLS is
available on Free, but this setup is a deployment preview rather than a commercial
availability guarantee. [Render Free limits](https://render.com/docs/free).

## Redeployment after the startup fix

In the existing service's Environment panel, import the updated private
`.neon-setup/cloud/.env.runtime.render`, or add the four public settings above.
Retain the rotated DATABASE_URL/JWT_SECRET_KEY and the existing Linux CA path.
Use the actual `API_ORIGIN` for JWT_ISSUER and the backend-only temporary
CORS_ORIGINS allowlist until Vercel is deployed; successful startup prints the
verified public origin.
Save, then Manual Deploy > Deploy latest commit. The build/start commands above
are unchanged. Do not add migration credentials or run migrations at startup.

A successful preflight logs settings/transport verification followed by role and
migration-head verification. If it exits 78, share only the safe diagnostic code.
Hosted health is not verified until this updated revision is deployed.

## Verification for this fix

The complete backend suite (254 tests, including rollback-only local database
integration tests), 105 frontend tests, TypeScript, production build and pip check
pass. Local and Neon Alembic comparisons report no pending changes at revision
`795150f8a1a2`. A read-only Neon preflight confirms TLS, restricted runtime grants
and nine empty application tables. A local real HTTP process using production
Render-mode settings and Neon verifies both health endpoints, HSTS, invalid Host,
disabled docs and aggregate 429 responses despite spoofed forwarded headers.
These are platform-contract simulations, not a claim that the hosted Render
revision has been redeployed. Local `.env` and cloud runtime/migration credential
values remain unchanged; only the private Render file's public transport settings
were updated. Production-secret scans of source and build output pass.

## Debug environment precedence and the startup parsing fix

Set the **service-level** variable `SALONPULSE_DEBUG=false` (literal boolean text,
no quotes/spaces). Remove `DEBUG`/`debug` and case-variant duplicates from the
service and linked groups where practical; SalonPulse retains generic `DEBUG`
only for backward compatibility. Do not override platform-provided variables.
Use Save, rebuild, and deploy so the new source and settings are deployed together.
Keep APP_ENV=production and HTTPS_ONLY=true; build/start commands are unchanged.

Pydantic accepts exact `false`, `False`, `0`, `off` and `no`. It rejects `release`,
literal quoted `"false"` and whitespace-padded boolean text. Invalid values are
never silently replaced with false. A real inherited non-boolean DEBUG in the
local execution environment reproduced the old failure despite a valid dotenv
DEBUG=false. This confirms a generic-name collision, not a boolean-parser defect.
The remote deployment's winning value/source cannot be proven from the supplied
field-only log; no Render runtime environment was dumped or accessed.

Priority remains explicit constructor > process environment > dotenv > default.
Within a source, SALONPULSE_DEBUG wins over DEBUG. A legacy process DEBUG can still
override a namespaced value found only in a lower-priority dotenv file: configure
the namespaced variable on Render itself. Programmatic `debug=` and model-dump
revalidation remain supported. Production/staging still reject effective true.

Safe startup diagnostics identify process/dotenv/default, selected known variable
name, boolean validity, conflicting case variants and quoting/whitespace flags.
No value, private path, credentials or environment dump is logged. The effective
process environment cannot reveal whether a provider group or parent shell
originally supplied a value. Render guarantees service-level values override
linked groups, but collisions between groups have no guaranteed precedence.
Save-only changes do not reach the running service until its next deploy. Sources:
[Pydantic settings priority](https://docs.pydantic.dev/latest/concepts/pydantic_settings/#field-value-priority),
[Render environment precedence and deploy choices](https://render.com/docs/configure-environment-variables).

This follow-up uses only database-free tests and makes no connections, migrations,
or writes to either database. Earlier database verification above is historical.

Follow-up verification: 265 backend tests discovered, **141 passed and 124 live
DB tests skipped**; all 11 new debug regressions pass, including a real local HTTP
startup with malformed inherited DEBUG and valid SALONPULSE_DEBUG. All 105
frontend tests, TypeScript, production build, pip check, UTF-8 checks and secret
scan pass. No database checks were run in this follow-up and neither database
was modified. The private Render template now uses SALONPULSE_DEBUG=false while
all credential values and local/migration configuration are preserved.

## Host identity startup fix

The 30 November logs fail with RENDER_HOST_IDENTITY_MISMATCH roughly seven
seconds after the start command, then restart. They do not show a long-running
build or database operation. The old combined check required a manually copied
TRUSTED_HOSTS list and a byte-exact external URL. This log cannot distinguish a
stale manual hostname from an equivalent URL with a trailing slash.

The host allowlist is now derived from validated Render platform metadata after
the expected service ID has been checked. Exactly one valid onrender.com host is
allowed. HTTPS origins permit only an absent port or port 443, and an empty/root
path. Arbitrary domains, credentials, non-HTTPS origins, other ports, paths,
queries, fragments and control characters remain rejected. No request header is
used to select the canonical hostname. Explicit mode remains unchanged.

For the existing service, remove the manually configured TRUSTED_HOSTS entry
(optional: a valid stale list is ignored in render_free mode). If manually added,
remove overrides for RENDER, RENDER_SERVICE_ID, RENDER_EXTERNAL_HOSTNAME and
RENDER_EXTERNAL_URL so Render supplies them. Keep EXPECTED_RENDER_SERVICE_ID,
RENDER_PUBLIC_INGRESS_ONLY, SALONPULSE_DEBUG, HTTPS_ONLY and credentials unchanged.
Do not remove our RENDER_PUBLIC_INGRESS_ONLY acknowledgement.

Deploy the latest commit with the existing build/start commands. A successful
settings check prints the verified public origin (never credentials). Metadata
failures now identify RENDER_EXTERNAL_HOSTNAME_INVALID or
RENDER_EXTERNAL_URL_INVALID_OR_MISMATCH rather than the old combined code.
If startup exits 78, act on that diagnostic rather than waiting through retries.
Provider variable definitions: https://render.com/docs/environment-variables.

This follow-up does not connect to or modify either database.

Host-fix verification: 270 backend tests discovered, 146 passed and 124 live DB
tests skipped. New cases cover stale/default host settings, exact host rejection,
HTTPS root equivalence, unsafe origin rejection and precise redacted diagnostics.
The real HTTP startup regression also uses a stale manual host and passes.
Pip check passes. No frontend files, credentials or database objects are changed.
