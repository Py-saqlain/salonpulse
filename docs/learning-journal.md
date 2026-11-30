# Learning journal: Days 1-10

These are the ten development stages reflected in Git history, not a claim of
ten consecutive calendar dates or invented engineering hours. Commit references
make the progression inspectable.

## Day 1 - Shell and boundaries

Built the React/TypeScript/Vite/Tailwind monorepo and mobile navigation
(`fb9ab84`). Python setup was postponed while connectivity/setup was slow, so the
first UI used labelled local mocks. Presentation, configuration and backend
ownership were kept separate. No unrecorded installer root cause is claimed.

## Day 2 - Appointments

Added creation, scheduled/walk-in management, edit/cancel/complete behavior and
local persistence (`be26588`). Stable references and duration-based intervals
were more reliable than names or equal start times. Editing must exclude itself
from conflicts; cancellation releases availability while preserving history.

## Day 3 - Shared directories

Customers, staff and services arrived in `bbd23f9`, `6ede8c4`, `ccce573`. Optional
phones need normalization and sensible null uniqueness. Inactivity must not erase
history. Unconfigured hours mean unavailable. Booked price/duration snapshots
keep old appointments stable when catalog values change.

## Day 4 - Backend foundation

Organized FastAPI packages, settings/CORS and PostgreSQL sessions (`056311b`,
`7293c4b`, `7b5a084`). Liveness and database readiness are different checks.
Virtual environments isolate dependencies. Secrets belong in ignored private
configuration, never source or public Vite variables.

## Day 5 - Integrity and migrations

Added UUID ORM entities, composite tenant FKs and Alembic (`8e1e52a`, `876f159`).
Database checks complement input validation. PostgreSQL's reflected
`TRIM(BOTH FROM name)` differed from the original index expression; normalizing
the ORM spelling removed false drift without recreating the index (`06c0901`).
Savepoints and rollbacks made constraint failures testable without losing data.

## Day 6 - Authentication and real APIs

Added User membership, Argon2id/JWT, role dependencies and business-scoped CRUD
(`5168e66` through `4ad85aa`). Login identity stayed separate from scheduling
staff. Registration creates business/owner atomically and assigns role server-side.
Live user state controls permissions. Business-root locking makes concurrent
booking decisions consistent, with a known throughput tradeoff.

## Day 7 - Integration

Resolved working-hours/description contracts, added the typed API client and
replaced prototype business state (`58f14b0` through `53ae419`). UUIDs, Decimal
strings, timezones and validation errors needed explicit contracts. Focus refresh
could discard editors; failed loads needed usable retry actions. Request aborts,
account-scoped state and bounded workspace reads reduced stale/cross-account data.
Case-insensitive filenames and browser readiness were fixed rather than hiding
failures by weakening application expectations.

## Day 8 - Payments and analytics

Added receipts, partial balances, idempotent writes and actual collected-revenue
reporting (`1761a2a` through `38b190d`). A booking's value is not money received.
Decimal arithmetic and payment timestamps define totals. A response may be lost
after commit; blindly generating a new payment nonce is unsafe. Session-only
retry limitations were documented before durable recovery replaced them.

## Day 9 - Hardening, performance and hosting

Durable intents/financial permissions, append-only audit and reconciliation
arrived with security/performance work (`a8398cd` through `e292cea`). Local stress
results showed fewer requests, rows and bytes; they did not prove hosted scale.
Separate runtime/migration roles and TLS prepared Neon (`2a4b583`, `46ef7d3`).

Deployment taught concrete lessons: a generic inherited DEBUG can collide with
application settings; namespacing and value-free provenance help. A dashboard
value alone does not prove the process value. Host metadata needs precise checks
without brittle copied-host equality. Safe check codes exposed CORS/JWT setup
problems; importing a complete verified configuration avoided piecemeal guessing.
No claim is made that every remote error was caused by an override.

Render Free public ingress avoids guessed proxy ranges and uses a deliberately
shared auth budget. That is an operational tradeoff, not distributed abuse
prevention. Vercel Hobby was verified for a noncommercial portfolio, with API CSP
and a separate project (`8b11a34`). An initial upload allowlist omitted frontend;
explicit exclusions fixed the layout while keeping secrets/backend files out.

## Day 10 - Acceptance and honest release

Added private, additive synthetic fixtures and live API/browser acceptance
(`07bf218`). Checks cover real tenant/permission boundaries, conflict locks,
Decimal SQL oracles and recovery after a committed payment response is dropped.
The browser must review an already recovered receipt before a new one; the
application's block was correct, and the harness was adjusted accordingly.

Reviewed all seven screens at four widths, captured actual screenshots, compacted
long business names and improved cold-start/rate-limit feedback (`bc02260`). The
stale Day 1 architecture was replaced. Disposable tests never disable immutable
audit protection; retained synthetic demo history is intentionally separate from
cleaned isolation probes. Documentation distinguishes functional completion from
commercial operating readiness.

## Junior-level interview questions and answers

**Why UUID references rather than customer names?** Names change and are not
unique. A stable ID preserves history after edits.

**What does multi-tenant mean here?** Salons share the app/schema; tenant-owned
operations are restricted to the authenticated user's business.

**Why composite FKs as well as API checks?** A valid UUID can belong to another
salon. Including business_id prevents that reference at the database boundary.

**What are 401, 403 and 404?** Missing/invalid authentication, insufficient role,
and hidden/inaccessible tenant resource respectively.

**Why separate User and Staff?** Login permissions and employee availability
have different purposes and lifecycles.

**Why Decimal?** Binary floats can round money unexpectedly. Decimal/Numeric,
decimal strings and integer paisa preserve two-decimal amounts.

**What is a transaction?** A unit that commits together or rolls back. A receipt
and its financial audit record must not survive independently.

**Does idempotency replace locking?** No. Keys deduplicate retries; locks also
prevent distinct concurrent requests from exceeding the balance.

**What if a payment response is lost?** Reconcile the original durable intent
and fingerprint before another submission; the server may already have committed.

**Why only an intent ID in browser storage?** Recovery needs a pointer, not a JWT,
amount or reference. The API rechecks the original user/business/appointment.

**Why memory-only JWTs?** This MVP trades refresh convenience for limited token
persistence. It does not make XSS harmless; CSP and input/dependency hygiene matter.

**Why UTC storage and a business timezone?** Instants stay unambiguous while local
hours and day/week/month reporting follow the salon's calendar.

**Why cancellation instead of deletion?** A slot can be released without losing
history, receipts or accountability.

**Why SQL aggregates and pagination?** One browser page is not a complete business
total. Loading all pages wastes bandwidth and memory.

**What does Alembic check prove?** It identifies metadata/schema drift. It does
not replace data-integrity, permissions or migration-behavior tests.

**Why can a boolean-looking setting fail?** Process variables can override dotenv,
names can collide, and quotes/whitespace can change text parsing. Inspect safe
provenance instead of dumping an environment full of secrets.

**Are local performance numbers an SLA?** No. They describe recorded synthetic
workloads, different response shapes and a specific workstation.

**What remains before charging salons?** Commercial hosting, restore drills,
monitoring, account lifecycle, abuse controls, governance and independent security
review. See production-readiness.md.
