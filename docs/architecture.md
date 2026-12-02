# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- What are the moving pieces, and how do they talk to each other?
- Where does each piece run?
- What is the request path for one representative user action, end to end?
- What did you decide *not* to build, and why?
## Moving pieces
- **Browser:** React + Vite SPA (Vercel)
- **API:** FastAPI on Render (`app/routers/`, `app/services/`, `app/schemas/`, `app/models.py`)
- **Database:** PostgreSQL on Neon

## How they talk
Browser → HTTPS/JSON (`Authorization: Bearer <JWT>`) → FastAPI → SQLAlchemy 2.0 → PostgreSQL. Secrets (`DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS`) live in environment variables, never in the repo.

## Current state (Steps 1–6)
- **Auth & users:** `POST /auth/login`, `GET /me`, and approver-only `GET /users` (`?role=requester|approver`).
- **Requisitions & line items:** CRUD in `Draft`, `archive`/`restore`, grouped SQL totals, pagination, and derived `is_overdue` (`app/services/requisitions.py`, `app/services/overdue.py`).
- **Lifecycle & receiving:** Single state machine in `app/services/lifecycle.py` (`submit`, `approve`, `reject`, `order`, `record_receipt`, `extend_needed_by`) with `SELECT ... FOR UPDATE` row locking and atomic audit events in `requisition_events`.
- **Approver assignments & queues:** `PUT`/`DELETE /requisitions/{id}/approvers/{approver_id}` in `app/services/assignments.py`, `assigned_approvers` on detail responses, and `status` + `assigned_to_me=true` queue filters.
- **Frontend:** Login, protected routes, requisition list with approver queue tabs (`All requisitions`, `Submitted queue`, `Assigned to me`), two-step draft create/edit, and detail page with lifecycle buttons, per-line receiving, needed-by extension, assigned approvers panel, and `Overdue` badge.

## Request path for one representative action: Approver approves or records final receipt
1. Browser clicks **Approve** (`POST /requisitions/{id}/approve`) or **Receive** (`POST /requisitions/{id}/lines/{line_id}/receipts`) through `api/client.js`, which attaches the Bearer JWT.
2. FastAPI router (`app/routers/requisitions.py`) runs `Depends(require_approver)` (`401` if unauthenticated, `403` if requester) and `Depends(get_db)` (one session per request; rolls back on any error).
3. Service (`app/services/lifecycle.py`) checks visibility via `get_visible_requisition` (`404` on others' drafts), locks the `requisitions` row with `SELECT ... FOR UPDATE` + `populate_existing=True`, checks `archived_at` (`409`), and verifies status/rules (`approval_limit` and eligibility for `approve`; `remaining` quantity for `record_receipt`).
4. For receiving, the service inserts an append-only `Receipt`, updates `line.received_qty`, stages a `receipt` event via `record_event`, calls `db.flush()` (since `autoflush=False`), checks in SQL whether all lines are complete, and if so runs `_apply_transition(..., "complete_receiving")` to set `status="received"`, `received_at`, bump `version`, and stage the `status_change` event.
5. The service commits once and builds `RequisitionDetailResponse` (including server total, `is_overdue`, and `assigned_approvers`) from the loaded record.

## Deliberately not building (yet)
- Stretch ideas (email notifications, department budgets, multi-level chains, vendor catalog).
- Frontend Audit Timeline panel is intentionally deferred until Goal 9's backend events endpoint is added.
- Still remaining for Goals 6–10: search/filter/sort expansion, bulk approve + CSV export, dashboard metrics, timeline/comments endpoints, and overdue alert dismissals.

## Deployment architecture(S2)

Browser → React + Vite frontend (Vercel) → FastAPI backend (Render) → PostgreSQL (Neon)

- The frontend gets the API address from `VITE_API_URL`, which is baked in at build time.
- The backend reads `DATABASE_URL`, `SECRET_KEY` and `CORS_ORIGINS` from environment variables.
- Database schema changes go through Alembic migrations.
- The backend allows requests only from the origins listed in `CORS_ORIGINS`.
- Login flow: `POST /auth/login` returns a token, then the frontend calls `GET /me` to load the user profile.

## Request path: create a requisition
Browser (React) -> API client adds the login token -> router checks the role
(requester only) -> service function validates and writes the requisition and
its "created" event -> one commit -> response with the server-calculated total.
Routers only handle HTTP. All rules live in app/services.

## Frontend structure
- `api/client.js`: centralized fetch client that attaches the Bearer token, normalizes string (`403`/`404`/`409`) and array (`422`) server errors into readable messages, and logs out on `401`.
- `AuthContext`: stores the logged-in user (`id`, `email`, `role`, `approval_limit`) from `GET /me`.
- Pages: login, overview, requisition list (with pagination, `Include archived`, and approver-only queue tabs), two-step draft form (`new` and `edit`), and requisition detail (lifecycle actions, per-line receiving, needed-by extension, `Overdue` badge, and assigned approvers panel).
- Action buttons are hidden by role/ownership/status for UX convenience, while the FastAPI backend remains authoritative.