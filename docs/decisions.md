# Decisions

Log the decisions that actually shaped this codebase — the ones where a real alternative existed and
you picked one. At least five entries. For each: what you chose, what you rejected, and why. At least
one entry must be a decision you later reversed — say what changed your mind. It can be any entry
below, not necessarily the last one; add a **Later reversed:** line to whichever one it is.

## Decisions S1

## 1. FastAPI over Django/Flask
Chose FastAPI. Rejected Django (too much hidden behaviour I'd struggle to explain) and Flask (more manual setup). FastAPI keeps each rule explicit.

## 2. PostgreSQL on Neon
Chose hosted Postgres for real NUMERIC types, CHECK constraints and reliable data. Rejected SQLite because the deployed server can't share a file on my laptop. Neon's free tier doesn't expire.

## 3. Money as Decimal / NUMERIC(14,2)
Never float, to avoid rounding errors in totals and limits.

## 4. Totals computed on the server, not stored
Total = sum of quantity x unit price at query time, so it can't go out of sync. Trade-off: sorting by total needs a join/aggregate.

## 5. Rejected is an event, not a status
Rejection returns the requisition to Draft and records an event with the reason. Rejected the idea of a resting Rejected status because the README says it returns to Draft.

## 6. Escalation = higher approval limit
Any approver can try to approve; the server refuses if the total exceeds their limit, and a higher-limit approver approves instead.

## 7. Approvers archive/restore
Archiving is a visibility flag, not an edit. Each action is logged. Archivingnjust means it won't be visible but it will still be active and calculated in the total values and limits.

FRONTEND DECISIONS
Create in two steps. Your backend has separate endpoints for requisitions and lines. Saving everything in one form would mean creating the requisition and then posting each line, and a failure halfway leaves a half-saved draft. Instead, "Create draft" posts the header, then moves to the edit screen, where each line add, edit or remove calls the API immediately and the page reloads the requisition. The total shown is always the server's number. State the trade-off: more requests, but never an inconsistent state.

Buttons by role are convenience only. Hide Edit unless the user is the owner and the status is Draft, but the server is the real gate. Test it by trying the forbidden action anyway.

Errors come from the server. Your API returns detail as a string for rules (404, 403, 409) and as an array for validation (422). The API client must handle both, joining array messages into readable text.

Money is a string end to end. Send "19.99", display what comes back, and never calculate with it in the browser. The line inputs can check the pattern (digits with at most 2 decimals) before sending, but the server's check is the real one.

Plain CSS, no UI library.
## Decisions S2
approval_limit IS NULL OR approval_limit >= 0 beacuse zero/positive limits are enforced in the DB

## Visibility: one shared rule
Requesters only see their own requisitions. Approvers see everything except
other people's drafts, because a draft is still the requester's private work.
Anything a user isn't allowed to see returns 404, not 403, so the API doesn't
confirm it exists. Side effect: nobody can archive a Draft (approvers can't see
it). I accepted that because a draft can just be edited or left alone.

## A PATCH that changes nothing writes no event
If the new values equal the old ones, I return the record and write nothing, so
the history only shows real changes. An empty body returns 422.

## Pagination limits
Default page 1, 20 per page, maximum 100, so nobody can request the whole table.
Newest first with id as a tie-breaker so rows don't jump between pages.

## Tests run on real PostgreSQL, not SQLite
My tables use JSONB and exact NUMERIC money, and SQLite handles both
differently, so tests could pass there and fail in production. Tests use a
separate Neon database (TEST_DATABASE_URL) and refuse to run if it matches
DATABASE_URL. The cost is slower tests.

## One commit per action, events staged in the same transaction
record_event only adds the event to the session. The service function changes
the data and commits once, so a change and its history entry are saved together
or not at all. A test breaks the event on purpose and checks nothing was saved.

## Audit log is one generic table
requisition_events has entity_type and a JSONB changes column for creates, edits
and deletes, plus separate old_status, new_status and reason columns for status
changes. Status changes stay easy to query for the timeline, and JSONB handles
the different shapes without a table per event. Cost: filtering inside JSONB is
harder. A database check also requires a reason on every rejection.

## Creating a requisition is two steps in the UI
The API has separate endpoints for the requisition and its lines. The form
creates the draft first, then opens the edit screen, where every line change
calls the API and reloads the total. More requests, but no half-saved state, and
the total always comes from the server.

## Money is a string everywhere
Sent and received as strings like "19.99". The browser never calculates a total.
This avoids float rounding errors.

## Changed my mind: Rejected is not a status
My first schema had a "rejected" status. The README says a rejection returns the
requisition to Draft, so I made it an event instead: one entry, Submitted to
Draft, with the reason. I removed it from the allowed statuses before applying
the migration.

## Changed my mind: how the rollback test works
My first rollback test shared one database session with the app, so it still saw
rows that production would have discarded, and it failed. I changed the test so
each request gets its own session, like production, and checked that it fails
when I break the commit order on purpose.

## Approver assignment rules (eligibility, idempotency, any non-archived status)
- **Eligibility:** When `requisition_approvers` has no rows for a requisition, any approver may approve or reject it; once one or more approvers are assigned, only those assigned approvers may approve or reject (`403` otherwise). Assignments do not restrict ordering or receiving, do not change status, and do not bypass approval-limit checks.
- **Idempotency & locking:** `PUT` and `DELETE /requisitions/{id}/approvers/{approver_id}` acquire a `FOR UPDATE` row lock on the parent requisition first so concurrent duplicates serialize cleanly. Assigning an already-assigned approver or removing a nonexistent assignment returns `200` with no duplicate row and no audit event; actual changes write one `updated` event atomically.
- **Allowed on any visible non-archived status:** Approvers can assign or remove approvers regardless of requisition status (including `ordered`), as long as the requisition is visible and not archived (`409` if archived). Restricting assignments to `submitted` only was rejected because teams may pre-assign approvers on their own drafts or update ownership/routing on `ordered` requisitions (such as for follow-up/alerts).
- **Approver queue & user directory:** `GET /users` and `GET /requisitions?assigned_to_me=true` are approver-only (`403` for requesters). `assigned_to_me=true` always filters to `submitted` requisitions assigned to the authenticated user (`422` if paired with another `status`).

## Decision 3

- **Chose:**
- **Rejected:**
- **Why:**

## Decision 4

- **Chose:**
- **Rejected:**
- **Why:**

## Decision 5

- **Chose:**
- **Rejected:**
- **Why:**
