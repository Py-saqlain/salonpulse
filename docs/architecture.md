# Architecture and database design

SalonPulse is an implemented multi-tenant portfolio MVP, not the Day 1 static
starter. React calls FastAPI over HTTPS; FastAPI validates, authorizes and queries
PostgreSQL through SQLAlchemy/psycopg. Browsers never connect directly to Neon.
Schema head: `795150f8a1a2`.

## Request boundary

1. Middleware validates transport/host settings and adds security headers. Exact
   CORS origins govern browser access.
2. HS256 signature, issuer/audience, subject and expiry are checked. The API then
   reads an active User; role and business membership come from that row.
3. TenantScope adds business ownership to reads/updates/deletes. Invalid auth is
   401, insufficient permission is 403 and inaccessible resources are 404.
4. Request-scoped sessions own transactions. Pools use pre-ping, bounded waits
   and statement limits. Imports never create tables.

```mermaid
erDiagram
    BUSINESS ||--o{ USER : authenticates
    BUSINESS ||--o{ CUSTOMER : owns
    BUSINESS ||--o{ STAFF : employs
    BUSINESS ||--o{ SERVICE : offers
    BUSINESS ||--o{ APPOINTMENT : schedules
    CUSTOMER ||--o{ APPOINTMENT : books
    STAFF ||--o{ APPOINTMENT : serves
    SERVICE ||--o{ APPOINTMENT : snapshots
    APPOINTMENT ||--o{ PAYMENT : receives
    APPOINTMENT ||--o{ PAYMENT_INTENT : recovers
    USER ||--o{ PAYMENT_INTENT : initiates
    USER ||--o{ AUDIT_LOG : operates
    BUSINESS ||--o{ AUDIT_LOG : owns
```

## Data responsibilities

| Table | Behavior |
| --- | --- |
| businesses | UUID tenant root, name, Asia/Karachi timezone, PKR currency |
| users | Membership, globally unique normalized email, hash, owner/staff role, active flag |
| customers | Stable IDs, optional normalized phone/notes; appointment-derived visits |
| staff | Employee identity, specialty, active status, nullable weekly-hours JSON |
| services | Active-name uniqueness per business, description/category, duration, Decimal price |
| appointments | Composite tenant references, aware times, status/type, booked snapshots |
| payments | Positive PKR receipts, method/reference, actor/time, idempotency key/fingerprint |
| payment_intents | Durable pending/recorded/cancelled state scoped to actor/business/appointment |
| audit_logs | Minimal action/operator/resource/time records and append-only trigger |

User is a login identity; Staff is an employee. Adding an employee does not create
a login. Registration creates a business and server-assigned owner atomically;
public input cannot choose business_id or role.

Appointments use `(business_id, related_id)` foreign keys. Financial references
and actors are tenant-constrained. Optional phones allow multiple nulls; provided
numbers are unique per business. Active service names use a normalized partial
unique index. Restricted FKs preserve referenced history.

## Scheduling

Business-local dates become aware UTC instants. Weekly days use Sunday=0. Shifts
are same-day; overnight shifts/holidays are not implemented. Unconfigured hours
mean unavailable. A service must fit fully inside a shift. Interval overlap, not
just equal start times, detects conflicts. Cancellation releases availability;
completed history remains. Walk-ins use server time and start in progress.

Booking, availability/catalog changes and financial writes lock the business
root. Reporting uses shared locks for consistent views. This conservative design
is for small-business correctness; heavier volume may need finer-grained locking
and database scheduling exclusions.

## Finance and recovery

Money uses Decimal/Numeric, decimal strings on the wire and integer paisa in the
payment UI. Booking snapshots survive catalog edits; repricing is explicit and
cannot fall below receipts. Collections use payment timestamps and business
calendar boundaries, never unpaid booking value.

Payments reject cancelled bookings/overpayments under the same lock. Keys plus
fingerprints return the original identical receipt and reject changed retries.
Receipt/audit rows commit atomically. Runtime grants and a trigger protect
append-only records. Reconciliation checks totals, receipt/audit correspondence,
intent consistency and future timestamps.

The browser persists only an opaque intent ID keyed by business/user/appointment.
Uncertain delivery or a new login requires reconciliation before another write.
Web Locks coordinate supported tabs; storage/lock failure blocks new payments.
JWTs remain in memory. Refresh intentionally requires login.

## Frontend and hosting

AuthContext checks user/business identity and clears tenant state on account
change. The typed API client handles cancellation, errors and expiry without
retrying mutations. Auth allows longer cold starts with accessible feedback;
ordinary reads retain shorter timeouts and retry UI.

Workspace endpoints aggregate in SQL and return bounded pages. Directories,
customer history and booking choices paginate independently. Obsolete requests
abort; focus refresh preserves editors. Lazy screens have error boundaries.

Vercel Hobby serves the noncommercial static portfolio. Render Free runs one API
process; pinned public ingress derives the exact platform host, ignores forwarded
metadata and uses shared auth budgets. Neon uses verified TLS and separate
runtime/migration roles. Guarded migrations run separately from web boot.

RLS, refresh tokens, password reset, invitations, tenant quotas and full operational
resilience are not claimed. See [readiness](production-readiness.md) and
[deployment](deployment.md).
