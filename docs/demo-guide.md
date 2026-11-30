# Private demo setup and salon-owner walkthrough

Live UI: https://salonpulse-omega.vercel.app
API: https://salonpulse-api.onrender.com

This is a noncommercial portfolio demo. Seeded names/receipts are synthetic.
Phones are omitted rather than inventing contacts that may belong to real people.
Do not enter actual customer or payment information.

## Private account setup

The additive initializer is `backend/app/demo.py`. Default mode prints a plan
without database access. Apply requires separately protected migration settings
and a Git-ignored state file. It verifies the dedicated Neon target/role and does
not create tables, change schemas or update existing tenants.

From `backend/` in the existing trusted checkout:

```powershell
$env:SALONPULSE_DEBUG = 'false'
.\.venv\Scripts\python.exe -m app.demo
.\.venv\Scripts\python.exe -m app.demo --apply --env-file ../.neon-setup/cloud/.env.migration --state-file ../.neon-setup/cloud/day10-demo.private.json
```

The private state stores generated owner/staff credentials and stable fixture
IDs. Open it only in your local editor: never commit it, print it, paste it into
chat, pass passwords in CLI arguments or show it in screenshots. The current
cloud directory has a restrictive operator ACL; apply equivalent OS permissions
on another machine. An authorized operator must obtain migration access privately.

Re-running with the same state verifies identity and **preserves** edits/history.
It does not reset dates, overwrite credentials or delete receipts. If the demo
exists without its manifest, setup refuses to guess ownership. Keep a protected
backup. User identities and roster employees are separate; public registration
cannot select an existing business or assign a staff role.

Fixtures: one labelled business, 8 customers, 3 staff with explicit hours, 6 PKR
services, past completed bookings/receipts and future appointments. Historical
backfill is one operator transaction with matching synthetic payment audit rows.
Subsequent demonstrations use normal live APIs. Acceptance adds intentional
cancellation/payment history, while its empty isolation-probe tenant is removed.

## Five-minute walkthrough

1. **Open the day.** Log in privately as demo owner. Show local timezone, status
   counts and collected revenue. Explain why unpaid bookings are not collections.
2. **Find a regular.** Search Ahmed or Fatima. Open appointment history and derived
   completed visits. Edit a note and show history surviving a name change.
3. **Team and menu.** Show hours, active status, service duration and PKR price.
   Explain that unconfigured hours are unavailable. Deactivation never silently
   cancels existing bookings and requires confirmation when bookings exist.
4. **Book quickly.** Choose synthetic records and a future local slot. Show an
   overlapping slot being rejected and the quick-add customer option.
5. **Handle a walk-in.** During configured hours, choose Walk-in. Server time
   starts it in progress; complete it and show retained history.
6. **Record a receipt.** Enter a partial cash/JazzCash amount and show the balance.
   Explain these are manual records, not actual money transfers. Complete the
   balance with another receipt and show the history.
7. **Finish with trust.** Show trends, audit and consistent reconciliation. Log
   out and use the private staff login: roster/catalog editing and financial
   reporting are restricted, while appointments and necessary balances remain.

Outside configured hours, demonstrate a future booking instead of assuming
all-day availability. For an existing recovered receipt, review it and choose
Record another payment before a new submission. Pending requests must first be
reconciled, confirmed or cancelled.

## Presenter checklist

- Warm `/health` and `/health/db` before a meeting. Free cold starts can take about
  a minute; delayed auth displays feedback without retrying the write.
- Use the stable production origin with exact CORS; never wildcard preview URLs.
- Prepare desktop and 390px views; release checks also cover 320/768/1280px.
- Keep credentials off-screen. Do not publish a shared owner password. Refresh
  intentionally ends login; close editors before changing accounts.
- Preserve the append-only demo audit/receipt history. Do not disable its trigger
  or delete financial rows to make screenshots cleaner.
- Respect shared auth budgets and Retry-After rather than repeatedly resubmitting.

## Acceptance and cleanup

`python -m app.acceptance --state-file ... --env-file ... --report ...` performs
mutating live demonstrations against the retained synthetic business. It is not
a reset command; the first release run is recorded in acceptance-results.json.
Its separate cross-tenant probe has no business records and is removed by exact
identity in finally, without removing original or intentional demo records.

The Chrome suite reads the same private manifest. Each recovery run can add a
synthetic PKR 125 receipt and matching audit row, retained deliberately. The
screenshots contain only the synthetic business. Fully disposable mutation and
concurrency tests run against guarded local rollback fixtures or newly owned
schemas, never Neon. There is no destructive demo reset command.
