# SalonPulse backend

Run commands below from `backend/` in Windows PowerShell. Use the existing
virtual environment; no PostgreSQL tables are created by this application.

```powershell
$env:SALONPULSE_DEBUG = 'false'
.\.venv\Scripts\python.exe -m pip install --upgrade pip==26.3
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --no-proxy-headers --no-access-log --no-server-header
```

With the environment activated, the startup command is also
`python -m uvicorn app.main:app --reload --no-proxy-headers --no-access-log --no-server-header`. This machine previously inherited
`DEBUG=release`; the application-specific `SALONPULSE_DEBUG` override above
prevents that unrelated variable from controlling SalonPulse. Legacy `DEBUG` is
still accepted only when the namespaced setting is absent from the same source.

## Private local configuration

Create or edit `backend/.env` privately in your editor. If it does not already
exist, copy `.env.example` to `.env`. Do not overwrite existing configuration.
Never put real credentials in source, shell commands, logs, or chat.

Set this line with your actual password only in the private `.env` file:

```dotenv
DATABASE_URL=postgresql+psycopg://salonpulse_app:REPLACE_WITH_URL_ENCODED_PASSWORD@localhost:5432/salonpulse_dev
```

Percent-encode special characters in the password, such as `@`, `:`, `/`, `#`,
and `%`, before putting it into the URL. Do this privately, not through a public
online encoder. `.env` is ignored by Git. Environment variables override `.env`;
restart the backend after changing configuration. JWT configuration is described
under Authentication below.

## Connection behavior

`app/db/session.py` owns one lazy synchronous SQLAlchemy engine and session
factory per application process. It requires the explicit `postgresql+psycopg`
driver. The psycopg binary extra supplies Windows-compatible driver libraries.
No database is contacted at import time or startup.

The pool allows 5 persistent connections plus 5 overflow connections per worker,
checks connections before reuse, recycles them after 1,800 seconds, and waits up
to 5 seconds for a pool slot. Connection and statement timeouts are 5 seconds.
These conservative defaults should be revisited when deployment worker counts
and PostgreSQL connection limits are known.

`get_db` provides a session per request. Session exit closes the session and
rolls back any uncommitted transaction. Registration explicitly commits its
business/user transaction atomically. Application
shutdown disposes the engine pool. SQL logging is disabled, parameters are hidden,
and handled database failures return a generic response.

## Health checks

- `GET /health`: HTTP 200, `{"status":"ok"}`, independent of the database.
- `GET /health/db`: executes `SELECT 1`; returns HTTP 200, `{"status":"ok"}`,
  or HTTP 503, `{"detail":"Database unavailable"}`. Missing or invalid
  configuration also returns 503. This check verifies connectivity only.
- `GET /docs`: existing Swagger documentation, unchanged.

After configuring the private URL and starting the server, verify locally:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/health'
Invoke-RestMethod 'http://127.0.0.1:8000/health/db'
```

Automated database tests mock SQLAlchemy or override FastAPI dependencies. They
do not require PostgreSQL or a real password. Live database connectivity must be
verified after you enter the private local URL. No credentials are generated.

## Migration configuration

Alembic reads `DATABASE_URL` from the same Pydantic Settings as FastAPI. No URL
is stored in `alembic.ini`; URL objects are passed directly to SQLAlchemy so
percent-encoded passwords do not pass through INI interpolation. All ORM
models are registered through `app.models` before metadata is inspected.

From `backend/`, inspect the revision and database state with:

```powershell
$env:SALONPULSE_DEBUG = 'false'
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic history
.\.venv\Scripts\python.exe -m alembic current
```

The initial revision is `b56e17b6641d` (`create initial salonpulse schema`). It
has been applied to the local development database. Other environments require
a separate migration deployment step; application startup does not create tables.

Future revision generation uses `python -m alembic revision --autogenerate -m
"describe schema change"` after the previous revision has been applied.
CLI autogeneration, `current`, and `check` use a PostgreSQL read-only transaction
and disable Alembic's automatic version-table creation. Programmatic callers of
inspection/autogeneration commands must set `config.attributes["read_only"] = True`.

Type and server-default comparisons are enabled. The named CHECK constraint
plugin detects added/removed checks; it does **not** detect expression changes
under an unchanged constraint name. Always review generated revisions, including
enum checks and any proposed drops. Model `onupdate` timestamps remain a
SQLAlchemy behavior, not a database trigger. Migration tests compile and compare
PostgreSQL DDL using a mock engine without executing database operations.

The active-service-name index uses `lower(TRIM(BOTH FROM name))` in the ORM,
matching PostgreSQL's reflected spelling of the original `lower(trim(name))`.
The existing index and initial revision are unchanged; index comparison remains
enabled without custom filters. The applied schema, including users, has no
drift.

## Optional live database integrity tests

The default suite does not connect to PostgreSQL. To include the live integrity
tests, run from `backend/` with the private `.env` configured:

```powershell
$env:SALONPULSE_DEBUG = 'false'
$env:SALONPULSE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:SALONPULSE_RUN_DB_TESTS
```

The live suite refuses any URL except the local `salonpulse_dev` database on port
5432 as `salonpulse_app`, and verifies the connected database/role/port too. Each
test creates unique temporary records inside an outer transaction, uses savepoints
for expected constraint violations, and rolls back on success or failure. Tests
never commit the outer transaction or run DDL. They check record IDs before/after the suite and confirm
that the existing service index was not recreated. No existing records are used
as update/delete targets. Both the initial and users revisions must already be
applied. Integrity fixtures use unusable test-only hash values; authentication
fixtures exercise real hashing. No persistent login accounts are created.

A live downgrade/upgrade round-trip requires a separately provisioned disposable
database. Never run that round-trip against `salonpulse_dev`.

## User model foundation

Revision `6d7519d70bb2` (`add users table`) depends on `b56e17b6641d`. It only
adds `users`, a business-ID index, and a global unique index on `lower(email)`.
The local development database is at `6d7519d70bb2`, with the users table present
and no persistent user accounts. `alembic heads` and `alembic current` show this
revision, and `alembic check` reports no pending changes. Other environments
require a separate migration deployment step.

User is a login identity independent of the employee Staff record. Email is
trimmed/lowercased on ORM assignment; database checks require normalized nonblank
email and a case-insensitive unique index prevents duplicates across businesses,
including inactive users. There is no redundant plain-email unique index.
Full name and password hash must be nonblank. The business foreign key uses
`RESTRICT`, and ORM relationships do not cascade-delete users. Timestamps and
UUID generation follow the existing models.

Roles are restricted to `owner` and `staff` in the ORM and database. Registration
uses an explicit input schema excluding role, business_id, is_active, and
password_hash; unknown fields are rejected. Server code assigns the new business
and active owner role and hashes the password before constructing a User. Future
staff invitation/role changes must require explicit authorization. Email syntax
is validated, while ownership/deliverability verification is not implemented.

Unit tests compile PostgreSQL migration DDL without executing it. Opt-in live
tests validate all six tables and check required membership, global normalized
email uniqueness, valid roles, business foreign keys, restricted deletion, and
server defaults. Fixtures are always rolled back and all six tables are checked
for unchanged record IDs afterward. Tests never apply migrations implicitly.

## Authentication

Install the pinned requirements in the existing virtual environment. Passwords
use pwdlib with Argon2id and independent random salts. Registration passwords
must contain 12–128 characters and cannot be entirely whitespace; spaces within
a password are preserved. Passwords and hashes are excluded from responses and
submitted values are omitted from validation errors.

Both endpoints accept **JSON**, documented at `/docs`:

| Endpoint | Request fields | Success |
| --- | --- | --- |
| `POST /api/auth/register` | `business_name`, `full_name`, `email`, `password` | HTTP 201: public user fields including `id`, `business_id`, `full_name`, `email`, `role`, `is_active` |
| `POST /api/auth/login` | `email`, `password` | HTTP 200: `access_token`, `token_type: "bearer"` |

Names are trimmed and emails are trimmed/lowercased. A globally unique email
conflict returns HTTP 409; PostgreSQL's unique index resolves concurrent races,
and registration rolls back both records if either insert or commit fails.
Missing users, wrong passwords, and inactive users receive the same HTTP 401
message. Unknown users still perform dummy Argon2 verification. Login responses
use `Cache-Control: no-store` and `Pragma: no-cache`.

Tokens use fixed HS256 with `sub` (canonical User UUID), `iat`, and `exp` claims.
Signature, algorithm, expiry, issued-at time, required claims, and subject format
are validated. `get_current_user` loads the live User and rejects deleted/inactive
accounts. Roles and businesses come from the database, not client-provided token
claims. Customer, staff, and service CRUD endpoints are described below;
appointment endpoints are described in the appointment-management section.

### Private signing-key setup

The signing key is read from `JWT_SECRET_KEY` through Pydantic Settings and must
contain at least 32 bytes. Use a cryptographically random key, not a memorable
password. To generate a key from **32 random bytes** and save it directly into
the existing ignored `backend/.env` without displaying it, run from `backend/`:

```powershell
.\.venv\Scripts\python.exe scripts/configure_jwt.py
```

This command only provisions a missing/blank JWT key. It retains an existing
valid key and preserves other settings; it stops if an existing key is too short.
It is a manual setup command, never executed automatically at server startup.
Do not paste the key into chat, source code, command arguments, or logs. Protect
the private file with your normal local account permissions. No real key is
included in `.env.example`. Restart the backend after provisioning. Environment
variables take precedence over `.env`, so remove any unintended JWT override
privately before starting the server.

Set `ACCESS_TOKEN_EXPIRE_MINUTES` privately if needed (default 30; allowed range
1–1440). A missing signing key leaves health/docs available while auth endpoints
return HTTP 503 without registering users. An explicitly configured key shorter
than 32 bytes fails settings validation with input values hidden.

### Authentication checks and deployment limits

The opt-in test command above includes live registration/login tests on the
guarded local development database. Registration commits occur inside an outer
test transaction, so all fixtures are rolled back; all six tables are checked
for unchanged IDs afterward. Tests use random, process-local signing keys rather
than the real `.env` key. Commit-time unique-conflict handling is also simulated
to exercise the concurrent-registration error path.

Before internet deployment, add rate limiting/abuse controls and HTTPS. Email
ownership verification, refresh tokens, password reset, MFA, token revocation,
and signing-key rotation are not implemented. Existing tokens expire naturally;
account deactivation is checked by the bearer dependency. Frontend token storage
and integration remain outside this backend task.

## Authorization and tenant isolation

`GET /api/auth/me` returns the active authenticated user's safe profile.
`GET /api/business/me` returns that user's own business: ID, name, timezone,
currency, and timestamps. Both accept `Authorization: Bearer <access token>`,
allow owner and staff identities, and send `Cache-Control: no-store`. Query
parameters or headers such as `business_id`, `role`, and `X-Business-ID` cannot
override identity, role, or business context. Passwords, hashes, and internal
settings are never included. No public test endpoints are registered.

Reusable FastAPI dependencies in `app/api/dependencies.py`:

- `get_current_user`: validates the JWT and loads the active login identity.
- `require_owner`: permits only owners; staff receives HTTP 403.
- `require_owner_or_staff`: permits both supported roles.
- `get_current_business`: loads the tenant root using the live user's business ID.
- `get_tenant_scope`: creates an immutable scope from that same user record.

Missing/invalid authentication returns HTTP 401 with a Bearer challenge.
Insufficient role permission returns HTTP 403. The current database role is
checked on each request, so a role change takes effect even for an older token.

CRUD services receive `TenantScope` via `Depends(get_tenant_scope)`.
`app/db/tenant.py` provides scoped `select`, `get`, `update`, and `delete` methods
for Customer, Staff, Service, and Appointment. Single-record operations combine
the business ID and resource UUID in the SQL predicate, including update/delete
statements. Missing and cross-business records produce the same HTTP 404.
Updates cannot change IDs, tenant ownership, or timestamps. Login users and
Business roots are excluded from these generic write helpers. Helpers do not
commit: the calling service owns transactions and must validate mutable fields.

Select role permission separately from scoping when introducing mutation
routes. Scoping does not itself grant permission to write or bypass historical
foreign-key restrictions. Existing composite foreign keys remain unchanged.
Login identity lookup by signed subject and tenant-root resolution are distinct
from tenant resource lookups. This is explicit application-level scoping, not
PostgreSQL row-level security: future code must consistently use these helpers.

Opt-in rollback-only tests cover independent business profiles, bearer failures,
deleted/inactive users, owner/staff permissions, role/tenant claim manipulation,
and cross-tenant reads/updates/deletes for all four resource models. Role test
routes are attached only to isolated test app instances.

## Customer, staff, and service CRUD

Each collection supports the following authenticated JSON API:

| Method | Path | Result |
| --- | --- | --- |
| POST | `/api/customers`, `/api/staff`, `/api/services` | HTTP 201 with the created record |
| GET | same collection paths | HTTP 200 paginated list |
| GET | collection path + `/{id}` | HTTP 200 with one tenant-scoped record |
| PATCH | collection path + `/{id}` | HTTP 200 with the updated record |
| DELETE | collection path + `/{id}` | HTTP 204 with no body |

Owners and staff identities can read all three resources and manage customers.
Only owners can create, edit, or delete staff and services. Every operation
derives the business ID from the current database user. Input fields such as
`business_id`, `id`, or `role` are rejected rather than mass-assigned. Cross-tenant
and missing UUIDs return the same HTTP 404; invalid UUID syntax returns HTTP 422.

Create fields (all records require a trimmed nonblank `name`, max 200 characters):

- Customer: optional `phone`, `notes` (max 4,000 characters).
- Staff: optional `phone`, `specialty` (max 200 characters), `active` (default true).
- Service: required integer `duration_minutes` (1–1,440), required `price` (PKR,
  nonnegative, max 12 digits including two decimal places); optional `category`
  (max 100 characters), `active` (default true).

Pakistani mobile formats `03...`, `923...`, `00923...`, and `+923...` are normalized
to `+923...`; spaces, parentheses, and hyphens are accepted. Missing/blank phone
numbers become NULL. Nonblank phones must be unique per business within their
resource type. Names need not be unique for customers/staff. Active service names
must be unique within a business after trimming and case normalization; inactive
duplicates are allowed, and reactivation is checked against that same index.

PATCH requires at least one supported field. Omitted fields are preserved;
explicit NULL clears nullable phone/notes/specialty/category fields. Required
fields cannot be cleared. Boolean fields require JSON booleans, and money values
are returned as decimal strings to preserve precision.

List query parameters are `limit` (default 20, range 1–100) and `offset` (default 0,
nonnegative). Responses contain `items`, `total`, `limit`, and `offset`. Counts
and rows are tenant-filtered, ordered by creation time descending then UUID for
stable pagination. There are no search/filter parameters yet.

Duplicate conflicts return HTTP 409 without exposing database details. Deleting
a record referenced by an appointment returns HTTP 409; history is never cascaded
away. Staff/services can instead be explicitly marked inactive using PATCH.
Service price/duration edits do not rewrite appointment snapshots or timing.
Staff hours and service descriptions are supported as described below; frontend integration remains pending.

The shared resource service commits validated writes atomically, including the
transaction opened by authentication; failures roll back the request session.
Deletion is permanent only for unreferenced records. Rollback-only integration
tests cover CRUD, tenant isolation, owner/staff permissions, pagination, invalid
inputs, normalized duplicates, and appointment-reference protection.

## Appointment management

Owners and staff can use POST/GET `/api/appointments` and GET/PATCH/DELETE
`/api/appointments/{id}`. All lookups and writes are tenant-scoped. Foreign or
missing customer/staff/service/appointment IDs return HTTP 404 without disclosing
another business's records.

POST accepts `customer_id`, `staff_id`, `service_id`, optional `booking_type`
(`scheduled` by default), and `starts_at` as an ISO datetime **with a timezone**.
Scheduled appointments require a future start time and begin `confirmed`.
Walk-ins use `booking_type: "walk_in"`, omit `starts_at`, and receive the server's
current UTC start and `in_progress` status. Both require active staff/services.
The server derives business ID, end time, price, duration, and initial status;
clients cannot supply snapshot/end/identity fields.

PATCH accepts customer/staff/service IDs, a timezone-aware start, status, and
`recalculate_service` (boolean). Only confirmed appointments can change booking
details. Booking edits must remain in the future, use active staff/services, and
pass the same overlap validation. Normal edits retain the saved price/duration.
Choosing a different service recalculates both snapshots; for the same service,
send `recalculate_service: true` explicitly to adopt current catalog values.
Recalculation also rechecks the newly computed end time for conflicts. Change
booking details and status in separate requests.

Status transitions are `confirmed -> in_progress -> completed`, with cancellation
allowed from confirmed/in-progress. Starting before the scheduled time is
rejected. In-progress booking details and terminal records cannot be edited;
cancelled bookings cannot be reactivated. Repeating the current status is an
idempotent no-op for booking fields. Early completion is allowed once started.

DELETE is **cancellation**, not permanent deletion: it returns HTTP 204 and keeps
the record available to GET/history. Repeated cancellation is safe. Completed
records cannot be cancelled/deleted (HTTP 409). Cancelled/completed records no
longer reserve a staff slot. Confirmed/in-progress intervals block overlapping
bookings for the same staff; adjacent intervals are allowed. Overlaps and invalid
transitions return HTTP 409, while invalid times/input return HTTP 422.

List responses use `items`, `total`, `limit` (1–100, default 20), and `offset`.
Optional filters are `date=YYYY-MM-DD`, `staff_id`, and `status`. Date means the
appointment's **start date in the business timezone** (Asia/Karachi by default),
with UTC boundaries calculated server-side. A foreign staff filter returns 404.
Appointment response timestamps are consistently serialized in UTC, independent
of the PostgreSQL session timezone.
Ordering is start time then UUID. Cancelled/completed rows remain included unless
filtered out.

### Concurrent booking protection

Each create/edit/status/cancellation transaction first locks its existing
Business row with PostgreSQL `FOR NO KEY UPDATE`. This serializes appointment
writes within that business, including staff reassignments and reschedules,
while other businesses remain independent. The engine explicitly uses
`READ COMMITTED`, so the conflict query after the lock sees preceding committed
bookings. Locks remain held until commit/rollback. Foreign-key checks and the
original constraints remain unchanged. No exclusion constraint was introduced.

This guarantee covers these API/service writers; direct SQL or future writers
must follow the same locking protocol. Lock timeouts safely roll back rather
than creating an unchecked booking. The coarse business lock is suitable for
this prototype; a later high-throughput design may use finer locks or a reviewed
database exclusion constraint. Leave and actual-duration tracking are not modeled.
Planned end times remain duration snapshots, not actual checkout.

Tests cover booking CRUD, walk-ins, snapshots, statuses, history, PKT date
boundaries, pagination, tenant checks, and two independent PostgreSQL connections
racing to create/reschedule into the same slot. Most tests roll back outer
transactions; concurrency tests commit uniquely marked disposable fixtures so
both connections can see them, then always run targeted cleanup. No persistent
test appointments or accounts are retained.


## Day 7 integration contracts

Migration `4eaceb800869` adds nullable JSONB `staff.hours` and non-null text
`services.description` (default empty string, at most 2,000 characters). Existing
staff remain explicitly unconfigured; no all-day availability is inferred.
Prior migrations are unchanged. Apply from `backend` with the existing venv:

```powershell
$env:SALONPULSE_DEBUG = "false" # process-only override if DEBUG=release is inherited
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Staff POST/PATCH and responses use `hours: null` or a nonempty weekly array:

```json
{"hours": [{"day": 0, "start": "09:00", "end": "18:00"}]}
```

Sunday is 0 and Saturday is 6; each day appears at most once. Times are `HH:mm`,
end must follow start, and overnight shifts are unsupported. Missing days are
nonworking days. New bookings, walk-ins and rescheduling must fit entirely into
one shift in the authenticated business's IANA timezone (normally Asia/Karachi).
Unconfigured hours or invalid availability return 422. Booking snapshots still
control the duration of existing appointments unless explicitly recalculated.

Hours updates that would invalidate confirmed/in-progress appointments whose
end is still in the future return 409. Reschedule/cancel those appointments first;
clearing hours follows the same rule. Staff/service deactivation with such
bookings returns 409 unless the owner explicitly sends:

```json
{"active": false, "confirm_upcoming": true}
```

Confirmation preserves bookings and history; it does not cancel or reassign them.
Inactive records cannot receive new/rescheduled bookings. Owners alone can edit
staff/services. `confirm_upcoming` is request-only and cannot bypass hours rules.
Service POST/PATCH accepts `description`; PATCH omission preserves it, and an
empty string clears it (null is rejected). All catalog writes share the existing
business booking lock, covering deactivation, hours, deletion and snapshot reads.
Tenant reads refresh loaded identities after locks to avoid stale availability.
Direct SQL writers must still follow this protocol. JSONB's database check validates
the array container/size; API schemas validate individual days/times and uniqueness.

OpenAPI documents safe 401/403/404/409/422/503 responses, including the Bearer
challenge. Validation details contain only `loc`, `msg`, `type`; domain errors
use a string `detail`. PATCH properties distinguish omission from forbidden null,
and the booking-create schema describes scheduled versus server-timed walk-ins.
Money remains a decimal string, IDs are UUIDs, and appointment timestamps are UTC.
Frontend mapping of `minutes` to `duration_minutes` remains an integration step.

### Payment model foundation

Revision `e11993c1b0a3` adds `payments` and the appointment tenant-key uniqueness
constraint used by its composite foreign key. Each UUID receipt belongs to one
business and appointment, with a positive finite `Numeric(12, 2)` PKR amount,
`cash`, `bank_transfer`, `jazzcash` or `easypaisa` method, optional reference,
timezone-aware `paid_at`, and creation/update timestamps. Multiple receipts are
allowed per appointment; references are not assumed globally unique. Referenced
appointments and businesses cannot be deleted through cascading relationships.

`app.services.payments.appointment_payment_summary` reads the booked price and
tenant-filtered receipt sum in one database statement. Status is derived as
`unpaid`, `partially_paid` or `paid`; a zero-price booking is paid, and an excess
receipt total is paid with zero balance due. Catalog price changes do not alter
the booked price used by this calculation. No status column is persisted.

The model foundation is extended by the authenticated receipt API below. No
gateway processing or refunds are implemented. Live payment constraint tests
use the existing `SALONPULSE_RUN_DB_TESTS=1` opt-in and always roll back fixtures.

### Authenticated payment API

Owners and staff can record payments with a Bearer token. History and analytics
require the owner role; staff are limited to balances and their own recovery requests:

- `POST /api/appointments/{appointment_id}/payments`: record a receipt (201),
  or return the original receipt for an identical idempotent retry (200).
- `GET /api/appointments/{appointment_id}/payment-summary`: owner/staff balances.
- `GET /api/appointments/{appointment_id}/payments?limit=20&offset=0`: owner-only paginated
  history (`items`, `total`, `limit`, `offset`) plus `summary` containing decimal
  strings `booked_price`, `total_paid`, `balance_due` and derived `state`.
- `GET /api/payments/{payment_id}`: owner-only tenant-owned receipt.

Example POST body (generate and retain a new random UUID v4 per intended receipt):

```json
{"amount":"250.25","method":"cash","idempotency_key":"638e0bb9-c32e-4f24-8394-c8cb9918dfe6"}
```

Optional `reference` is trimmed and limited to 200 characters. Optional `paid_at`
must include a timezone and cannot be in the future; omission uses the server
timestamp. Amounts must be finite, positive and fit Numeric(12,2) without rounding.
The four supported methods are `cash`, `bank_transfer`, `jazzcash`, `easypaisa`.
Responses include receipt UUID, business/appointment UUIDs, amount, currency,
method, reference, paid_at, idempotency_key and audit timestamps. They exclude the
internal request fingerprint. No client-supplied business, role or currency is
accepted. Pagination limits are 1-100, with a nonnegative offset.

Reuse the same idempotency key and payload after a network failure; do not
generate a new key for a retry. Keys are unique within a business. A changed
appointment, amount, method, reference or explicitly supplied timestamp with the
same key returns 409. Formatting-equivalent amounts and UTC-equivalent timestamps
are normalized. A retry of an existing receipt remains safe after cancellation.
Different keys represent separate intended partial payments, even with equal
amounts; this API does not guess duplicates from amount or payment reference.

Migration `9b54ee7f2482` adds nullable key/fingerprint columns for existing model-era
receipts, a paired-value CHECK and tenant-scoped uniqueness. API submissions always
require a key. It does not rewrite or delete prior receipts.

New payments against cancelled appointments and payments exceeding the current
balance return 409. Invalid input returns 422; missing/invalid authentication 401;
inaccessible tenant-owned UUIDs 404; database unavailability 503. Payment writes
share the business row lock with booking and catalog writes. Appointment price
recalculation cannot reduce the booked price below recorded receipts. History
reads take the same lock so their totals and page are consistent. This deliberately
serializes writers within each business; direct SQL writers must use the same
locking/validation protocol. There are no payment update/delete endpoints or
external settlement checks, so existing receipts remain a local accounting record.

For real HTTP verification from `backend`:

```powershell
$env:SALONPULSE_DEBUG = 'false'
$env:SALONPULSE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -B tests/live_payments.py
```

This starts a separate temporary local Uvicorn server and uses two uniquely
marked businesses, including concurrent requests. Credentials stay in memory;
cleanup removes only those fixtures and verifies every application record-ID
baseline. The complete automated suite also tests transactional booking/payment
races using the same guarded local development database.


### Receipt-based revenue analytics

`GET /api/analytics/revenue` is available only to authenticated owners in
only their own business. Optional `date=YYYY-MM-DD` selects a calendar reporting
date; omission resolves today using the business timezone. Unknown query fields,
including business_id, are rejected. There is no client-selected tenant context.

The response includes tenant identity, PKR currency, timezone, reporting date,
`daily`, `weekly` (Monday start) and `monthly` objects with `start`,
`end_exclusive` and decimal-string `collected` totals. A zero-filled 30-day `trend`
ends on the reporting date, and `method_breakdown` covers that same window for
all four payment methods. Every collection uses Payment.paid_at, never booking,
completion or receipt-created timestamps. Existing receipts on cancelled
appointments still count as collected; refunds/gateways are outside scope.

`outstanding` and `appointment_counts` (paid, partially_paid, unpaid) are current
all-date balances on non-cancelled appointments, not historical balances as of
an optional reporting date. Zero-price appointments are paid. Receipts are summed
per appointment before joining bookings, preventing double counting across partial
payments. PostgreSQL aggregates grouped local payment dates/methods and Decimal
arithmetic preserves paisa. The business lock makes collection and outstanding
queries consistent with receipt and booking writers. No schema migration is needed.

Focused tests cover exact boundary inclusion/exclusion, leap/year/month/week
boundaries, zero data, partial payments, completed-unpaid bookings, cancelled
receipts, timezone-specific today, roles and tenant isolation. Run the complete
backend suite with the documented local database opt-in; fixture writes roll back.


### Financial audit limitations

Migration `894cc829413f` adds durable `payment_intents`, a nullable receipt actor
for legacy compatibility, and composite tenant foreign keys. It does not rewrite
previous receipts. Intent creation stores the frozen request server-side without
recording a payment. Confirmation records the payment and marks its intent in the
same transaction. Reconciliation, cancellation and acknowledgment share the
business lock with payment and appointment writes. One unresolved intent per
user/business/appointment is enforced by a partial unique index. Unknown nonce
reconciliation creates a terminal tombstone, blocking delayed creation. Terminal
outcomes must be explicitly acknowledged before another intent can be created.

Under `/api/appointments/{appointment_id}/payment-intents`, POST creates a request
using PaymentCreate; GET `/active` finds the actor's unresolved request; POST
`/{intent_id}/reconcile`, `/confirm`, `/cancel`, `/acknowledge` returns state,
resolved flag and balance. Only pending requests return their frozen payload;
recorded results never return receipt history. All lookups require the authenticated
user, business and appointment. Other users/tenants receive 404. Direct-API clients must retain their request key or adopt the intent protocol for
recovery; the legacy direct receipt API binds new receipts to the actor, rejects another actor's replay and
rejects keys reserved by recovery intents. Legacy actorless receipts remain
owner-readable, but are not replayable by a public API actor.

Browser storage holds only scoped UUID metadata; JWTs and payment payloads stay
in memory or on the server. Web Locks coordinate tabs and storage failures fail
closed. A new login to the same user recovers unresolved server intents even if
local metadata was lost. Deliberately new submissions by different employees are
not deduplicated by amount/reference. Do not delete intent records or tombstones.
Owners alone can read financial analytics and history; staff can record payments,
read necessary balances and reconcile their own intent.

Immutable metadata now attributes financial writes to operators; see the audit
contract below. Provider settlement reconciliation, refunds/corrections,
production load testing, deployment hardening and backup/restore drills remain
outside the current implementation. Direct SQL writers must honor application
locking and validation; there is no aggregate overpayment database constraint.


## Immutable audit history and ledger reconciliation

Revision `1deb66be8c11` adds `audit_logs` and the `audit_logs_immutable` PostgreSQL
statement trigger. UPDATE, DELETE and TRUNCATE raise SQLSTATE 55000, including
empty-table attempts. A composite business/operator foreign key prevents
cross-tenant attribution and restricts removal of referenced users/businesses.
A partial unique index permits only one `payment.recorded` event per receipt.
Polymorphic resource UUIDs survive normal service deletion; no personal or payment
payload is copied into audit history. There is no mutable `updated_at` column.

The authenticated server-created TenantScope carries the live operator UUID.
Audited services require an operator and flush audit rows within resource_write;
there is no independent audit commit. Coverage: payment recording (direct and
intent confirmation), appointment creation/edit/status/cancellation/repricing,
service create/update/delete, intent creation and pending cancellation. Replays
and repeat cancellation do not create duplicate payment/cancellation events.
Authentication attempts and personal-directory field changes are not logged by
this financial audit module. SQL clients bypassing these services must provide
correct audit entries in their transaction and follow the business lock protocol.

- GET `/api/audit-logs`: owner-only `items`, `total`, `limit`, `offset`.
  Query `limit` 1-100 (default 20), nonnegative `offset`, optional enum `action`
  and UUID `resource_id`; unknown fields are rejected. Safe event fields are
  `id`, `business_id`, `operator_id`, `action`, `resource_id`, `created_at`.
- GET `/api/finance/reconciliation`: owner-only, no query fields. Response contains
  tenant/timezone, currency PKR, `as_of`, Decimal strings `collected_total`,
  `active_booked_total`, `active_paid_total`, `cancelled_collected_total`,
  `outstanding_total`, booleans `totals_match`/`consistent`, and issue counts:
  `overpaid_appointments`, `payments_without_matching_audit`,
  `audits_without_matching_payment`, `inconsistent_payment_intents`,
  `future_dated_payments`.

Both reads use the same business lock as financial writers. Reconciliation spans
all records, never a paginated subset. Collected = active paid + cancelled paid;
active booked = active paid + outstanding. Cancelled receipts stay collected, and
cancelled bookings are excluded from outstanding. Missing legacy audits trigger
review without inventing historical operator attribution. Checks report internal
ledger consistency, not provider settlement, fraud detection or automatic repair.
No customer names, emails, phone numbers, references, passwords or JWTs appear in
audit rows or reconciliation results. IDs remain subject to access/retention policy.

Run rollback-only tests with the existing database opt-in. Committed race tests
create a uniquely named `salonpulse_test_<UUID>` schema, migrate it, and drop only
that owned/marked disposable schema afterward. Public row IDs are compared before
and after. Browser tests use the same isolation with a dedicated API on 8010 and
Vite on 5174. Do not delete audit records or disable triggers for fixture cleanup.

Append-only protection covers ordinary DML, not a database owner/superuser disabling
triggers or changing DDL. Production needs a separate migration owner, restricted
runtime role, immutable backups/monitoring and a reviewed retention policy. The
current application role still owns the local development schema.

## Production security

[Deployment requirements and limitations](../docs/production-security.md) describe
validated production/staging settings, trusted proxy chains, HTTPS, security
headers and logging boundaries. The public `.env.production.example` template
contains no signing key or database password; never overwrite the local `.env`.

Use `python -m app.serve --host 127.0.0.1 --port 8000` behind the trusted TLS edge.
The launcher disables server-level forwarded-header interpretation and request
access logging, removes the server version header, and runs one process. Only
configured proxy CIDRs influence client IP/scheme; other forwarding metadata is
ignored and stripped before routing. Public HTTP is rejected, and HSTS is emitted
only on verified production HTTPS. Production docs/OpenAPI default to disabled.

Login/register limits default to 10/minute and 5/hour in production (120/minute
and 60/hour locally). Limits include invalid POST bodies, are thread-safe and
memory-bounded, and return 429/Retry-After without revealing account identity.
Auth bodies over 16 KiB return 413. Limits reset on restart and are per-process;
shared edge enforcement and Argon2-aware request/concurrency budgets are required
for distributed deployments. JWT issuer/audience are mandatory in production;
Argon2id, live user status, role checks, tenant filters and financial locks remain
in place. No schema migration is needed.

Application exceptions return redacted errors and fixed log markers. Independent
proxy/hosting/tracing logs still need explicit redaction and access control. The
security regression suite verifies proxy spoofing, IP normalization, concurrent
limits, capacity/expiry, HTTPS/hosts/CORS/headers, token claims, body limits and
startup/exception redaction. Run all tests with the existing DB opt-in, and keep
credentials private throughout verification.

## Bounded workspace and performance

`GET /api/workspace` uses the authenticated business and accepts `view` (dashboard,
customers, staff, services, appointments, analytics or audit), `page`, `q`, `status`,
`category`, `day`, `staff_id`, `customer_id`, and `history_page`. Unknown parameters
are rejected. Directory/appointment/history pages contain at most 20 rows;
dashboard upcoming bookings contain at most five. SQL counts and sums cover all
matching tenant records, not just returned rows. Customer visits/last completed
visit, staff daily/upcoming counts, booking display names and payment balances
are computed server-side. Payment balances are batched for each bounded page.
Financial history/analytics remain owner-only; necessary balances remain available
to staff. No client-supplied business identity is accepted.

`GET /api/booking-options/{customers|staff|services}` accepts `q` and `offset`,
returning 20 safe records plus total/offset/limit. Search covers the whole tenant,
not just the current page. Individual lookups remain tenant-scoped. Workspace page
bounds are 0-5,000; legacy list/options offsets are bounded at 100,000. Refine
filters for deeper results; cursor pagination remains future work.

Migration `795150f8a1a2` (parent `1deb66be8c11`) adds only four indexes: tenant-first
customer/staff/service ordering and payment timestamp aggregation with amount and
method included. Existing indexes/constraints are preserved. Reporting uses shared
business locks so readers coexist; these still exclude existing financial/booking
writers and preserve coherent snapshots at READ COMMITTED. Mutation locks and
atomic audit writes are unchanged. Pool caps remain 5+5 per process; worker counts
must fit the PostgreSQL connection budget.

See [performance measurements](../docs/performance.md) for reproducible isolated
load tests, measured tradeoffs and deployment limitations.

## Hosted deployment preparation

See [the Vercel/Render/Neon runbook](../docs/deployment.md). The Render Blueprint
runs the secure launcher after a read-only role/schema preflight. Production uses
Neon's direct endpoint with the existing bounded SQLAlchemy pool. Restricted
runtime permissions exclude DDL and changes/deletes to payments/audit records.
Migration credentials remain in a separate operator environment; the explicit
migration runner validates the exact target and expected revision before writes.
The runtime never executes migrations. Local `.env` and database are unchanged.
