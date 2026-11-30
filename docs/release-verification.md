# Day 10 release verification

Date: 30 November 2026 (Asia/Karachi). Intended tag: v1.0.0-mvp.
Frontend: https://salonpulse-omega.vercel.app
Backend: https://salonpulse-api.onrender.com

## Evidence

| Check | Result |
| --- | --- |
| Backend unittest, with local DB opt-in | 274 passed; no skips |
| Frontend Node tests | 107 passed |
| TypeScript and production build | Passed |
| Deployment CSP/API-origin guard | Passed |
| Live API acceptance | 107 checks, 88 HTTP requests |
| Live Chrome acceptance | 120 checks; final rerun recorded in browser-acceptance-results.json |
| Local Alembic current/check | 795150f8a1a2; no pending changes |
| Neon role/TLS/schema verification | See database-release-verification.json |
| pip check | No broken requirements |
| npm audit | Zero reported vulnerabilities (production and full tree) |
| Secret scans | Known active credentials: zero source/build/history matches; staged verification before commit |

API and browser checks are separate from automated test counts; no coverage
percentage is claimed. The API run took 45.67 seconds including network and
sequential test work, not a throughput benchmark. Machine-readable evidence:
[API](acceptance-results.json), [browser](browser-acceptance-results.json),
[database](database-release-verification.json).

## Verified workflows and boundaries

Customer CRUD/validation; staff hours/status; services/price snapshots; scheduled
bookings, edits, cancellation and walk-in completion; concurrent slot conflict;
manual partial/full payments; duplicate replay, overpayment rejection, concurrent
intent confirmation and response-loss recovery; owner-only financial history,
analytics/audit/reconciliation; cross-tenant read/update/delete rejection; exact
business currency/timezone and revenue versus independent SQL Decimal oracles.

Browser checks cover seven screens, directory editors, quick customer/booking and
payment dialogs at 320, 390, 768 and 1280px, role-specific navigation, refresh/login
recovery and no unexpected CSP/console errors. These are Chrome viewport tests,
not physical iOS Safari/Android certification. Slow-login feedback is tested by
delaying one real request, not by weakening auth or mocking a financial result.

## Data and safety

The intentional Gulberg Studio synthetic tenant remains, with generated private
owner/staff credentials, labelled names and no real phone numbers. Financial/audit
history is retained. The separate empty isolation probe was removed by exact
identity. Local DB regressions use rollback transactions and newly owned marked
schemas; their safety helpers compare original public record identities.
No audit trigger, table, production record, existing credential or unrelated
hosting project was deleted/disabled. Demo setup re-runs preserve existing edits.

## Performance review

The prior Day 9 raw measurements remain in performance-*.json. The stress catalog
changed from 252 requests/25,200 rows/11,796,638 bytes to one bounded workspace
request/25 rows/6,181 bytes. The response shapes deliberately differ. Mixed-read
p95 fell from 1,501.74ms to 627.95ms in that local synthetic profile. These are not
new hosted measurements. Current entry JS is about 264KB / 84KB gzip, with lazy
screens. Review found bounded reads, an aggregated per-page payment query,
existing tenant-first indexes and a 5+5 connection pool; no arbitrary pool growth
or unbounded full-directory load was introduced.

## Operational limitations

Memory-only JWTs require login after refresh. Free cold starts/restarts remain
possible; auth waits longer and shows status but does not replay a mutation.
Process-local shared auth budgets can be exhausted and reset on restart. The
portfolio deployment is not commercial-ready; see production-readiness.md.

## Reproduction

Use the existing backend venv and private configuration. Run unittest with
SALONPULSE_DEBUG=false and SALONPULSE_RUN_DB_TESTS=1, then pip check and read-only
Alembic current/check. Run npm test, typecheck and build with the explicit Render
API origin. The live acceptance operator tool and Chrome script read only ignored
credential manifests; do not put passwords in their arguments or publish them.

Final milestone commits and the release tag are recorded in Git. The tag is only
created after the final hosted checks and secret review pass.

Final browser rerun passed 120 checks, including delayed-auth feedback and one
auth request, all screens/dialogs at four widths, an unused synthetic receipt
fixture, a real dropped commit response, refresh/re-login recovery and staff UI
permissions. Nine screenshots were refreshed after the sidebar change.

The OSV lookup initially flagged the local venv packaging tool pip 25.2, not
application runtime libraries. It was upgraded only inside that venv to verified
stable pip 26.3. A repeated lookup of all 36 installed packages returned no known
advisories. Render's existing build pip 26.2.2 also returned no known advisories;
no manual Render build change or global Python update was needed. Evidence:
[backend advisory lookup](backend-advisory-results.json). This is a known-database
lookup, not proof of absence of vulnerabilities or an independent security audit.

Known-active credential review checked 229 source/build paths and 518 Git-history
blobs with zero matches. Private configuration/demo credentials remain untracked;
the local environment hash is unchanged. This does not exclude unknown historical
secrets. Machine-readable results: [secret review](secret-review-results.json).
Final regressions were repeated after the pip remediation: 274 backend tests and
107 frontend tests passed, with no backend skips. TypeScript, build, pip check and
local Alembic checks passed again. The original public development data identities
were preserved by the guarded rollback/disposable-schema test helpers.

Final hosted checks confirm both health endpoints, public frontend/CSP and exact
allowed/disallowed CORS. A live demo token verifies with the previously rotated
private signing key. Financial reconciliation remains consistent against an
independent SQL Decimal total. Temporary isolation probes and pending demo
payment intents are both zero; intentional demo receipts/audits remain.
