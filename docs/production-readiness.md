# Production readiness: portfolio MVP versus commercial service

## Verdict

SalonPulse is a functional, tested portfolio MVP for guided noncommercial demos
with synthetic data. It is **not approved for paying salon onboarding**. Vercel
Hobby is noncommercial; Free hosting is not an availability/support commitment.

## Completed and verified

- Customer/staff/service management, bookings/walk-ins, history and working hours.
- Partial/full manual receipts, durable retries, analytics, audit and reconciliation.
- Active-user authentication, owner/staff permissions and tenant scoping.
- Composite FKs, booked snapshots, serialized writes and atomic financial audit.
- Production settings, exact CORS/CSP/hosts, HTTPS ingress and safe diagnostics.
- Restricted runtime grants, separate migration role, verified TLS, no schema drift.
- PostgreSQL regressions, desktop/mobile browser checks and synthetic screenshots.
- Private demo credentials and retained fixtures separated from temporary probes.

[Release evidence](release-verification.md) gives exact results and qualifications.
These checks are not a penetration test, regulatory/accessibility certification or
proof of production-scale resilience.

## Required before commercial onboarding

| Priority | Work | Acceptance criterion |
| --- | --- | --- |
| Launch blocker | Commercial hosting/capacity | Permitted commercial plan, budgets, measured connection/compute/storage capacity |
| Launch blocker | Backup/disaster recovery | Scheduled backups, retention, off-site strategy, successful timed restore drill |
| Launch blocker | Monitoring/incident response | Error/latency/availability alerts, responsible operator, runbooks and escalation |
| Launch blocker | Data governance | Privacy policy, retention/deletion/export, consent/access records, Pakistan-specific legal review |
| Launch blocker | Account lifecycle | Verified invitations, staff provisioning, password reset/recovery and ownership verification |
| Launch blocker | Abuse/tenant quotas | Distributed auth limits, resource-write limits, storage quotas and signup-abuse controls |
| Launch blocker | Independent security review | Threat model, advisory scan, external review and critical-finding remediation |
| Launch blocker | Change control | Staging, protected checks, migration recovery and rotation runbooks |
| Before financial reliance | Receipt corrections/refunds | Audited reversals, cancellation/payment policy and real settlement checks |
| Before wider rollout | Browser/accessibility review | Real iOS/Android, keyboard/screen-reader checks beyond emulated Chrome widths |
| Scaling gate | Hosted load testing | Production-like load, lock contention, pool capacity and storage-growth measurements |

## Known limitations

- JWTs stay in memory. Refresh/close/expiry requires login. No refresh tokens,
  password reset, MFA, centralized token revocation or automatic key rotation.
  Database active-user checks still reject inactive accounts.
- Render Free sleeps/restarts. Auth has a longer timeout and wake-up status, but
  outages remain possible. Failed reads are retryable; mutations are not replayed.
- Auth budgets are process-local, shared across visitors in render_free mode and
  reset on restart. One visitor can exhaust them. This is not durable/per-client
  abuse protection. Keep one API process and review before scaling.
- Pinned ingress mode is only for Render Free's public-only topology. Private
  ingress or another compute/network plan requires a new security review.
- Employee records do not provision logins. That remains a private operator task.
- Working hours are same-day only. No overnight shifts, holidays/leave, multi-branch
  scheduling or recurring bookings.
- Business-level locking favors correctness but can bottleneck a busy tenant.
  Pagination does not imply unlimited scale.
- Safe payment recovery requires browser storage and Web Locks. Only opaque IDs
  persist. Clearing a pointer does not delete server intents; recovery remains
  bound to the original user/business/appointment.
- JazzCash/Easypaisa etc. are manual receipt methods, not gateway integrations.
  No refunds, settlement matching, tax engine or subscription billing.
- Audit covers implemented sensitive/financial operations, not every read or
  administrative action. Legal retention/deletion still needs operational design.
- Tenant isolation is application scoping plus constraints, not PostgreSQL RLS.
  Trusted migration access can read multiple businesses and must stay restricted.
- Direct SQL operators must preserve application workflow rules. The demo tool
  is a guarded synthetic initializer, not a general data-import interface.

## Safe portfolio operation

Keep credentials private; use no real contacts or financial information. Never
turn off audit protection to reset a demo. Use rollbacks/new owned schemas for
disposable tests and retain labelled demo history intentionally. Unit-test counts,
local stress numbers and emulated mobile checks do not constitute an SLA. A human
maintainer remains responsible for the hosted demo and its usage.
