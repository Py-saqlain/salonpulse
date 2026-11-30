# SalonPulse

**A salon's working day, from the first booking to the last receipt.**

[Live portfolio demo](https://salonpulse-omega.vercel.app) · [API health](https://salonpulse-api.onrender.com/health) · [Demo walkthrough](docs/demo-guide.md) · [Production readiness](docs/production-readiness.md)

SalonPulse is a mobile-first, multi-tenant salon-management MVP for Pakistani
barbershops and beauty salons. It brings appointment books, customer notes and
payment records into one workspace, with PKR pricing and Pakistan-local time.
The hosted version is a **noncommercial portfolio demonstration**, not a service
accepting paying salons.

![Actual dashboard with synthetic salon data](docs/images/dashboard-desktop.png)

## What works

- **Customers:** searchable records, create/edit, protected deletion, normalized
  optional Pakistani phones and appointment-derived visit history.
- **Staff:** specialties, active status and weekly hours; deactivation confirmation
  preserves upcoming bookings. Employee records are separate from login accounts.
- **Services:** categories, descriptions, durations, Decimal PKR prices and booked
  price/duration snapshots. Active names are unique within a business.
- **Appointments:** scheduled bookings, walk-ins, editing, cancellation,
  completion, filters and duration-based conflicts within working hours.
- **Payments:** partial/full cash, bank transfer, JazzCash and Easypaisa receipts;
  overpayment prevention, idempotency and refresh-safe recovery. These are manual
  records, **not payment gateway integrations**.
- **Reporting:** collected revenue, method breakdown, trends, outstanding balances,
  staff workload, append-only audit history and financial reconciliation.
- **Controls:** owner/staff permissions, tenant-scoped queries, composite foreign
  keys and transaction serialization.

| Desktop analytics | Mobile payments |
| --- | --- |
| ![Actual analytics](docs/images/analytics-desktop.png) | ![Actual mobile payment dialog](docs/images/payment-mobile.png) |

Screenshots are from the hosted app using deliberately labelled synthetic data.
No real contacts or credentials are shown. More screens:
[appointments](docs/images/appointments-desktop.png), [customers](docs/images/customers-desktop.png),
[staff](docs/images/staff-desktop.png), [services](docs/images/services-desktop.png),
[audit](docs/images/audit-desktop.png).

## Architecture

```mermaid
flowchart LR
    Browser[React + TypeScript / Vite] -->|HTTPS JSON + memory-only Bearer token| API[FastAPI]
    API --> Auth[Verified user and business context]
    Auth --> Tenant[Business-scoped SQLAlchemy queries]
    Tenant -->|psycopg / verified TLS| DB[(PostgreSQL on Neon)]
    Vercel[Vercel Hobby: static frontend] --- Browser
    Render[Render Free: one API process] --- API
```

A shared schema uses required `business_id` ownership derived from the database
user. Composite foreign keys prevent cross-business appointment references.
Business locks serialize booking/payment writes; consistent reporting uses shared
locks. This favors small-salon correctness, not unlimited concurrency.
[Database relationships](docs/architecture.md).

Nine tables: businesses, users, customers, staff, services, appointments,
payments, payment_intents and audit_logs.

## Technology

| Layer | Implementation |
| --- | --- |
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS, lucide-react |
| API | Python 3.13, FastAPI, Pydantic Settings |
| Data | PostgreSQL 17, typed SQLAlchemy ORM, psycopg 3, Alembic |
| Security | Argon2id via pwdlib, HS256 via PyJWT, explicit CORS/CSP/hosts |
| Hosting | Vercel Hobby + Render Free + Neon; portfolio use only |
| Verification | Python unittest, Node test runner, PostgreSQL and Chrome CDP |

## Security boundaries

Passwords are hashed. JWTs stay in memory; roles/business membership come from
live users. Financial history, analytics, audit and reconciliation are owner-only;
staff can record receipts and see necessary balances. Receipt/audit writes commit
atomically. Browser recovery stores only opaque, scoped intent IDs.

Production requires HTTPS, independent secrets, verified database TLS and exact
origins. Render Free uses pinned public ingress, ignores forwarded headers and
applies conservative **shared** auth limits. Runtime/migration roles are separate.
Secrets are ignored and never Vite variables. No external security audit or
PostgreSQL RLS enforcement is claimed.

## Run locally: Windows PowerShell

Prerequisites: Node 24, Python 3.13 and PostgreSQL 17 with a dedicated local
`salonpulse_dev` database/application role. Reuse existing private settings and
virtual environments; the creation commands below are for a fresh checkout.

```powershell
git clone https://github.com/Py-saqlain/salonpulse.git
Set-Location salonpulse
Set-Location backend
py -3.13 -m venv .venv
$env:SALONPULSE_DEBUG = 'false'
.\.venv\Scripts\python.exe -m pip install --upgrade pip==26.3
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
# Privately configure the local DATABASE_URL and JWT_SECRET_KEY first.
# Verify the dedicated local database target before migrating.
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.serve --host 127.0.0.1 --port 8000
```

In another terminal, starting at the repository root:

```powershell
Set-Location frontend
npm.cmd ci
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000'
npm.cmd run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Local docs: http://127.0.0.1:8000/docs.
[Backend configuration and private secret setup](backend/README.md).
VITE_* values are public: never put database/JWT credentials in them.

## Verification and measured improvements

[Release evidence](docs/release-verification.md): **274 backend tests**,
**107 frontend tests**, **107 live API checks**, and
**120 live browser checks**. These are separate suites, not
coverage percentages. TypeScript, builds, dependency consistency, read-only schema
comparisons and credential scans are recorded there.

| Recorded local stress profile | Before | Optimized |
| --- | ---: | ---: |
| Dashboard catalog requests | 252 | 1 bounded workspace request |
| Records materialized | 25,200 | 25 |
| Response bytes | 11,796,638 | 6,181 |
| Mixed-read p95, 10 concurrent workers | 1,501.74 ms | 627.95 ms |

These are recorded local synthetic results, not hosted latency promises. Response
shapes differ deliberately. The current production entry chunk is about
**264 KB / 84 KB gzip**, with screens loaded separately.
[Raw measurements, workload and caveats](docs/performance.md).

From `backend/`:

```powershell
$env:SALONPULSE_DEBUG = 'false'
$env:SALONPULSE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic check
Remove-Item Env:SALONPULSE_RUN_DB_TESTS
```

DB tests guard the local target and use rollback transactions or newly owned
schemas. They skip without opt-in and never target Neon. From `frontend/`, run
`npm.cmd test`; set the explicit HTTPS API URL before `npm.cmd run build`.
Deployment also runs `node scripts/check-deployment.mjs`.

## Demo access and scope

[Private setup and five-minute walkthrough](docs/demo-guide.md). Ask the maintainer
for guided seeded access; credentials are never published. Synthetic demo history
is retained intentionally, separately from temporary isolation probes.

Refresh requires login. Render Free may cold-start, and shared auth limits can
affect simultaneous visitors. Password reset/invitations, refunds, gateways,
subscription billing and full operational controls are outside this MVP.
**Do not onboard paying salons on this portfolio deployment.**
[Commercial prerequisites](docs/production-readiness.md).

## Project notes

- [Architecture and database design](docs/architecture.md)
- [Deployment and exact environment settings](docs/deployment.md)
- [Days 1-10 learning journal and interview questions](docs/learning-journal.md)
- [Security contract](docs/production-security.md)
- [Final release evidence](docs/release-verification.md)
