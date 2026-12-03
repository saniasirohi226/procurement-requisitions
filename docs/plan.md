# Plan

Answer each of these, in your own words.

- How did you break the work into sessions?
- What order did you build in, and why that order?
- What did you estimate versus what it actually took?
- What did you cut when you ran short?
## Build order and why
Core rules first (lifecycle, permissions, history), since everything else reads their data. Dashboard and alerts last because they only read data.
Deployment done in S1 so deployment problems appear early.

## Session 1:(setup, deployment, design (schema + decisions))estimated 2h, actual 4h 40min
Done: repo, FastAPI skeleton, Neon database, Render deployment,/health checks the database schema draft, first decisions.
Cut/changed: nothing yet.

## Day 2(30th November): estimated 5h, actual 10h
Done: requisition and line endpoints, audit events, tests, React list, form and
detail screens.
Went slower than planned: deployment setup (Render) and test speed (the suite
took over 20 minutes against a remote database).
Changed: Rejected status removed; rollback test rewritten.
## Day 3 (Steps 1–6 completed):
- **Step 1 (Schema & migration):** Added `RequisitionApprover` and `Receipt` models (`app/models.py`) and Alembic migration `3c1a0b615669`, plus DB constraint tests (`tests/test_schema_constraints.py`).
- **Step 2 (Lifecycle state machine):** Added `app/services/lifecycle.py` (`TRANSITIONS`, `_apply_transition`, `SELECT ... FOR UPDATE` + `populate_existing=True`) and `submit`, `approve` (exact `Decimal` approval limits + higher-approver suggestion errors), `reject` (trimmed non-blank reason, returns to `draft`), and `order`.
- **Step 3 (Receiving, overdue & needed-by):** Added `POST /requisitions/{id}/lines/{line_id}/receipts` (append-only `Receipt`, `db.flush()` before SQL completeness check, `ordered -> received` + `received_at` + version bump only on final receipt), `app/services/overdue.py` (`current_date()`, Python + SQL `EXISTS` `is_overdue` without N+1), and `PATCH /requisitions/{id}/needed-by`.
- **Step 4 (Assignments & approver queue):** Added idempotent `PUT`/`DELETE /requisitions/{id}/approvers/{approver_id}` (`app/services/assignments.py`), `GET /users` (`?role=approver`), `assigned_approvers` on detail responses, `status` + `assigned_to_me=true` queue filters on `GET /requisitions`, and matching frontend UI.
- **Step 5 (Verification & tests):** Added `ReceiptCreate` boolean-rejection check and formal `pytest` suites (`tests/test_lifecycle.py`, `tests/test_receiving_overdue_extension.py`, `tests/test_assignments_and_queue.py`) against `TEST_DATABASE_URL`.
- **Step 6 (Frontend workflow):** Added lifecycle action buttons, inline rejection form, per-line receiving controls, needed-by extension form, `Overdue` badge, and verified approver queue tabs (deferring the Audit Timeline panel to Goal 9).
- **Remaining:** Goal 6 (full search/filter/sort), Goal 7 (bulk approve + CSV export), Goal 8 (dashboard), Goal 9 (timeline/comments endpoints + timeline UI), and Goal 10 (overdue alert dismissals).

Decision: Change requisition-event deletion from CASCADE to RESTRICT.
- Initially chosen: Use ON DELETE CASCADE so deleting a requisition would automatically delete its audit events.
- Later reversed: Changed the event foreign key to ON DELETE RESTRICT and removed ORM delete-orphan behavior.
- Why: Deleting a requisition must not silently erase its audit history. Preserving the complete, append-only audit trail was more important than automatic cascading deletion.
- Final approach: Requisition events are protected from deletion through the requisition relationship; line items still use CASCADE.