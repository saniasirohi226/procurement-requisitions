# AI prompts

Trying to achieve : Initial User Model and Alembic Migration Setup
Prompt 1:
Project: FastAPI + SQLAlchemy 2.0 + PostgreSQL (Neon). Read docs/schema.md. Task: create ONLY the users table as a SQLAlchemy 2.0 model in app/models.py (id, email unique, password_hash, role limited to 'requester'/'approver', approval_limit NUMERIC(14,2) nullable). Set up Alembic and generate the first migration. Add a CHECK so requesters have no approval_limit and approvers must have one. Don't commit. Explain every file simply.

What i got:
A SQLAlchemy 2.0 User model using modern Mapped types and mapped_column.
Database CHECK constraints ensuring valid roles (ck_users_role) and enforcing that requesters have approval_limit IS NULL while approvers have approval_limit IS NOT NULL.
Alembic initialization (alembic.ini, alembic/env.py) wired to Base.metadata.
First migration script generated: 1a0e6c2c90f0_create_users_table.py.

What I corrected:
The initial autogenerate attempt failed because Alembic attempted to connect to the remote Neon host over the network to inspect existing tables, but the runner was in a sandboxed offline environment. To resolve this, env.py was adjusted and the migration generation was run with the appropriate network privileges, then verified offline with alembic upgrade head --sql to inspect the generated DDL before applying it to the database.

Trying to achieve : Enforcing Non-Negative Limits in Model and Migration
Prompt 2:
Add CHECK (approval_limit IS NULL OR approval_limit >= 0) to the users table, in both the SQLAlchemy model and the not-yet-applied migration file (edit the existing migration, don't create a new one). Don't apply it and don't commit. Show me the final constraint list for the users table.

Result:
Updated app/models.py to add ck_users_approval_limit_non_negative.
Direct amendment of alembic/versions/1a0e6c2c90f0_create_users_table.py to add the constraint definition in op.create_table(...).
The final constraint list confirmed via static SQL generation: primary key, unique on email, not-null constraints, and three explicit check constraints.

Correction:
Rather than creating an unnecessary second migration file for a table that was not yet deployed to production, the existing initial migration file was edited in place to prevent migration clutter and maintain a clean git history.

Trying to achieve: Authentication, JWT Issuance, and Role Guards
Prompt 3:
Add login to the app. Use the bcrypt package directly (no passlib) and PyJWT. In app/security.py: hash_password, verify_password, create_token (expiry 8h, SECRET_KEY from env), get_current_user dependency, require_approver and require_requester. Add routers/auth.py with POST /auth/login (emails lowercased) and GET /me. 401 for bad/missing token, 403 for wrong role. Don't commit. Explain each function simply.

Result:
Direct password hashing and verification using bcrypt.gensalt(), bcrypt.hashpw(), and bcrypt.checkpw().
PyJWT token generation with standard sub, role, iat, and exp (+8 hours UTC) claims.
get_current_user dependency decoding tokens and returning the user, raising 401 on missing or expired credentials.
Role-guard dependencies require_approver and require_requester returning 403 on role mismatch.
Routes for POST /auth/login and GET /me.

Correction:
FastAPI's default HTTPBearer(auto_error=True) was raising 403 Forbidden for missing headers instead of the RFC standard 401 Unauthorized. Configured HTTPBearer(auto_error=False) and handled missing credentials explicitly to return 401 with WWW-Authenticate: Bearer.
Ensured unknown email lookups return the exact same 401 error message as invalid passwords ("Invalid email or password") to prevent account enumeration vulnerabilities.

Trying to achieve: Environment-Driven CORS for Frontend Integration
Prompt 4:
Inspect the existing CORS configuration in app/main.py. If CORS origins are currently hardcoded, update the configuration to read allowed origins from the CORS_ORIGINS environment variable (comma-separated). Default to http://localhost:5173 for local development. Strip whitespace from each origin. Do not allow wildcard (*) origins. Update .env.example with the new variable. Preserve the existing middleware behavior. Run the backend tests. Do not commit changes.

Result:
Centralized CORS_ORIGINS parsing in app/config.py that reads comma-separated origins from os.getenv("CORS_ORIGINS").
Origin sanitization stripping whitespace and explicitly filtering out any accidental wildcard (*) entries.
Fallback default to http://localhost:5173 if the list is empty.
Updated app/main.py referencing CORS_ORIGINS in CORSMiddleware.
Updated .env.example documentation and verified with passing backend tests.

Correction:
The original app/main.py had hardcoded localhost:5173 directly in the router definition, which would break cross-origin requests once the frontend was hosted on Vercel or custom domains. Moving this configuration to environment variables allows seamless deployment across staging and production without modifying application code.

## Day 2
I used Antigravity to write 60-70% of the code and Claude and ChatGPT to plan and
review. I read and tested what it produced.

### Models and migration
Prompt: [Read docs/schema.md completely before making any changes.

TASK:
Implement SQLAlchemy 2.0 models and exactly ONE new Alembic migration for:

1. requisitions
2. line_items
3. requisition_events

IMPORTANT:
The users table already exists. Do not modify its model, schema, constraints, or existing migration.

STEP 1 – REVIEW EXISTING PROJECT

Before coding:
- Inspect the existing SQLAlchemy models and database configuration.
- Inspect the Alembic configuration and existing migrations.
- Check how models are imported and registered in Alembic's target_metadata.
- Read docs/schema.md and use it as the source of truth for table fields, relationships, nullability, and data types.
- Follow existing project naming conventions.

STEP 2 – REQUISITIONS MODEL

Implement all fields specified in docs/schema.md.

Requirements:
- owner_id must reference users.id.
- Status values must be restricted to: draft, submitted, approved, ordered, received.
- Default status must be draft.
- Do not include rejected as a status.
- Use NUMERIC(14,2) for monetary columns.
- Add an integer version column with default 1.
- Add a nullable archived_at column.
- Add indexes on owner_id and status.
- Enforce valid status values at database level using an appropriate CHECK constraint.

STEP 3 – LINE ITEMS MODEL

Implement all fields specified in docs/schema.md.

Requirements:
- requisition_id must reference requisitions.id.
- ordered_qty must be an integer greater than zero.
- unit_price must be greater than or equal to zero.
- received_qty must be between zero and ordered_qty.
- Use NUMERIC(14,2) for unit_price.
- Set appropriate defaults and nullability according to docs/schema.md.
- Add an index on requisition_id.

Implement the quantity and price rules as named database-level CHECK constraints, not just application-level validation.

STEP 4 – REQUISITION EVENTS MODEL

Implement all fields specified in docs/schema.md.

Requirements:
- Link each event to its requisition using a foreign key.
- Follow the event structure and field definitions in docs/schema.md.
- Ensure the model supports events such as created, archived and restored.
- Preserve the event history according to the delete behavior specified in the schema.

STEP 5 – RELATIONSHIPS AND CONSTRAINTS

- Use SQLAlchemy 2.0 typed mappings (Mapped and mapped_column).
- Define appropriate ORM relationships where needed.
- Use explicit foreign-key delete behavior consistent with docs/schema.md.
- Give important CHECK constraints and indexes clear, descriptive names.
- Do not introduce unnecessary columns, tables, or relationships.
- Avoid changes to unrelated existing models.

STEP 6 – ALEMBIC MIGRATION

Generate exactly ONE new Alembic migration.

Requirements:
- Create only the three new tables.
- Do not modify the users table.
- Do not modify existing migration files.
- Ensure upgrade() creates the tables, constraints, foreign keys and indexes correctly.
- Ensure downgrade() drops the new tables in the correct dependency order.
- Check that Alembic detects all three models through target_metadata.
- Review the generated migration for missing or unexpected changes.

IMPORTANT:
- Generate the migration file only.
- Do NOT execute alembic upgrade or downgrade.
- Do NOT connect to or modify Neon.
- Do NOT commit anything.
- Do NOT implement API endpoints or frontend functionality.]. 

Result: tables and constraints. I checked the constraints in
Neon and asked for the rejection-reason check before applying.

### Endpoints
Prompt: [Read docs/schema.md and the existing code first. If anything below
conflicts with docs/schema.md or existing decisions, STOP and tell me
before coding.

Implement with the existing auth dependencies. Routers are thin (HTTP
only); rules live in app/services/requisitions.py.

ENDPOINTS
- POST /requisitions (requester only)
- GET /requisitions, GET /requisitions/{id}
- PATCH /requisitions/{id} (owner only, Draft only)
- POST /requisitions/{id}/archive and /restore (approver only)
- POST, PATCH, DELETE /requisitions/{id}/lines[/{line_id}] (owner only,
  Draft only)

VISIBILITY (one shared rule used by list, detail, archive, restore and
all line endpoints)
- Requesters see only their own requisitions.
- Approvers see everything except other people's Drafts.
- Anything a user may not see returns 404, not 403. Wrong role returns 403.
- Archived are hidden by default; include_archived=true shows them.

PAGINATION
- page=1, page_size=20 by default, maximum page_size 100; invalid values
  are rejected with 422. Response includes total count. Newest first, with
  id as a tie-breaker.

PATCH
- Editable fields only: title, vendor_name, department, needed_by.
  Unknown fields are rejected. Omitted fields are left unchanged. An empty
  body is 422. If no value actually changes, make no change, write no
  event, return the current record. Record only fields that changed.

LINES
- Clients may send description, ordered_qty, unit_price only. received_qty
  is never accepted (reject it); it defaults to 0.

ARCHIVE / RESTORE
- Archiving an already archived requisition, or restoring one that is not
  archived, returns 409 with a clear message.

ERRORS
- Not owner/visible: 404. Wrong role: 403. Not Draft for edits: 409.
- Invalid input: 422 (blank title or vendor, quantity <= 0, price < 0 or
  more than 2 decimals).

TOTALS
- total = SUM(ordered_qty * unit_price) in SQL. For lists, join a grouped
  aggregate subquery (requisition_id, SUM) so there are no N+1 queries;
  use SQL aggregation for the detail total too. Requisitions with no lines
  have total 0.00. Never accept a total from the client. Use Decimal;
  return money as strings.

AUDIT EVENTS (table requisition_events)
- Helper record_event() ADDS an event to the session WITHOUT committing.
  The service changes data, calls the helper, and commits once, so a
  change and its event succeed or fail together.
- Types now: created (requisition and line items; changes = snapshot),
  updated (changes = {field: {"old":..., "new":...}}), deleted (removed
  line; changes = snapshot), archived, restored.
- entity_type is 'requisition' or 'line_item'; line events use the parent
  requisition_id.
- In `changes`, money is a decimal string like "45000.00", dates and
  timestamps are ISO strings, never floats.
- No code may update or delete events.

Do not commit. Do not run migrations. Explain each file in plain language.]. 


My first version missed rules (visibility on the detail
endpoint, 409 on archive twice, pagination limits, received_qty not writable).
I caught that in review and rewrote the prompt.

### Tests
Prompt: [Write pytest tests for the requisition and line item endpoints. Read
docs/schema.md and the existing code first. If anything below conflicts
with them, STOP and tell me before writing tests.

TEST DATABASE
- Tests run against a real PostgreSQL database from the env var
  TEST_DATABASE_URL. Refuse to start (clear error) if it is missing or
  equal to DATABASE_URL. Never touch DATABASE_URL. Do not use SQLite.
- Create the schema once per test session (metadata.create_all or alembic
  upgrade head), and clear all tables between tests so tests are
  independent. Override the app's get_db dependency to use the test
  database.
- Fixtures create users using the existing hash_password: requester1,
  requester2, and approvers with limits 5000.00 and 50000.00. Add a helper
  to log in and return auth headers.
- Move the existing auth tests onto this same setup so there is one
  consistent test configuration.

TESTS TO WRITE
Permissions
- A requester can create and read their own requisition.
- requester2 gets 404 on requester1's requisition for detail, patch, line
  add/edit/delete, and archive.
- An approver gets 403 creating or editing a requisition or a line.
- A requester gets 403 on archive and restore.
Visibility
- Approvers see submitted requisitions but not other people's Drafts
  (list and detail, 404). Set status directly in the test database.
- Archived requisitions are hidden by default and shown with
  include_archived=true.
Pagination
- Defaults page=1 and page_size=20; max page_size 100; invalid values
  (0, negative, 101, non-numbers) give 422; the total count is correct;
  ordering is stable (newest first, id as tie-breaker).
Validation
- Blank title or vendor, quantity <= 0, negative price, price with more
  than 2 decimals, unknown fields, and received_qty sent by a client are
  all rejected.
PATCH
- Omitted fields are preserved; an empty body gives 422; a PATCH that
  changes nothing writes no event; only changed fields appear in `changes`.
Archive / restore
- Both work and write events; archiving twice and restoring a
  non-archived requisition both give 409.
Line items
- Add, edit and remove work in Draft; all three give 409 when the status
  is not draft; received_qty starts at 0.
Totals
- 3 x 19.99 + 2 x 5.50 is exactly "70.97"; a requisition with no lines has
  "0.00"; the list endpoint's total matches the detail total; the number of
  SQL statements for the list does not grow with the number of
  requisitions (count statements with a SQLAlchemy event listener, compare
  1 requisition vs 10).
Audit events
- created, updated, deleted, archived and restored events have the
  expected event_type, entity_type, actor_id and `changes`; money in
  `changes` is a decimal string and dates are ISO strings, never floats;
  events read back ordered by created_at, id; line events use the parent
  requisition_id.
Transaction atomicity
- Monkeypatch record_event to raise an exception, perform a create, a
  PATCH and a line add, and verify the business change was NOT saved
  (use TestClient(app, raise_server_exceptions=False) or call the service
  directly, and check the database afterwards).

RULES
- Do not change application code to make tests pass. If a test exposes a
  bug, report it and do not hide it.
- Do not commit. Give me the exact commands to run all tests and a single
  test file on Windows PowerShell. Explain the fixtures in plain language.]. 

AI got something wrong here: the rollback test shared a
session with the app and failed. I found the cause in conftest.py and fixed it.

### Frontend
Prompt: [Goal: add the requisition screens to the existing React + Vite app in
frontend/. Read these first and match them exactly: app/schemas.py and the
routers (response shapes, field names, query params), frontend/src/api/client.js,
the existing AuthContext, ProtectedRoute, NavBar, routing and the existing
post-login redirect. Do not guess field names or response formats.

HOW TO WORK
- Work in stages. After each stage, stop, summarize what you built, and wait
  for me to say "continue". Do not start the next stage on your own.
- Do not commit. Plain CSS only, no UI library.
- Explain each file in plain language so I can describe it in an interview.
- Remind me to log this prompt in docs/ai-prompts.md.

STAGE 0 - FINDINGS (report first; change only what is listed here)
Report these findings, then make ONLY the minimal fixes listed:
1. The exact structure of the GET /requisitions list response (names of the
   items array, total count, page, page_size, etc.) and of the detail
   response (line_items, total, archived_at, owner_id, status). Use these
   exact property names later.
2. What GET /me returns and the exact property names for the user's id and
   role in the existing AuthContext. Use the existing context; do not add
   a second copy of authentication state. If the id is missing from the
   context, tell me and make the minimal fix.
3. CORS in app/main.py: the frontend will send GET, POST, PATCH and DELETE
   with Authorization and Content-Type headers. If allow_methods or
   allow_headers is missing any of these, make the minimal fix, keeping
   origins read from CORS_ORIGINS (no wildcard).
4. Error shapes: rule errors (403, 404, 409) return `detail` as a string;
   validation errors (422) return `detail` as an array of objects with
   `msg` and `loc`. Update client.js so both become one readable message
   string (for 422, join "field: message" lines). Network failures show a
   friendly message. Keep the existing 401 behaviour (log out).
Make no other changes in Stage 0.

STAGE 1 - LIST PAGE (/requisitions) -- do NOT build the form or detail
pages in this stage
- Table: title, vendor, department, status badge, total, needed-by, and
  owner (show what the API returns, probably owner_id; do not add backend
  fields).
- Page controls using the API's real page, page_size and total fields; an
  "Include archived" checkbox sending include_archived=true.
- A "New requisition" button visible only to requesters.
- Rows link to /requisitions/:id (the page itself comes in Stage 3; a
  placeholder route is fine).
- Loading, empty and error states (show the server's message).
- Add a nav link "Requisitions". Change the EXISTING post-login redirect so
  it lands on /requisitions; do not add a second competing redirect.

STAGE 2 - FORM (/requisitions/new and /requisitions/:id/edit)
- Create is two steps. On /requisitions/new, fields: title, vendor_name,
  department, needed_by (date input). "Create draft" posts the requisition,
  then navigates to /requisitions/:id/edit.
- On the edit page: a header form with a Save button (PATCH; send only the
  fields that changed; do nothing if nothing changed) and a lines table with
  add, edit and remove. Each line action calls the API immediately, then
  reloads the requisition so the TOTAL shown is always the server's value.
  Never calculate a total in the browser.
- Line fields: description, ordered_qty, unit_price (text input, sent as a
  STRING such as "19.99"). Show received_qty read-only; never send it.
- Client-side checks before sending (the server stays authoritative and its
  messages are always shown): title, vendor and department required;
  ordered_qty a positive whole number; unit_price digits with at most two
  decimal places.
- Only the owner of a Draft can use the edit page. If the API returns 404
  or 409, show the server's message.
- Do not add unsaved-changes warnings.

STAGE 3 - DETAIL PAGE (/requisitions/:id)
- Read-only: all fields, status badge, lines table with received qty, the
  server's total, and an "Archived" banner when archived_at is set.
- Show Edit only when requisition.owner_id === user.id and
  requisition.status === "draft" (both ids are numbers).
- Approvers see Archive or Restore (whichever applies) with a confirmation.
  After an action, reload the data; on failure show the server's message
  (for example 409).
- No timeline yet (that endpoint comes later).

RULES FOR ALL STAGES
- Role and owner buttons are only a convenience; the server enforces
  permissions.
- Money is a string end to end; display exactly what the server returns.
- Put /requisitions/new before /requisitions/:id. All routes behind
  ProtectedRoute.
- Use the existing api client for every request; no direct fetch calls.
- Keep components small and readable.].

CHanges I did: I cross-checked it with ChatGPT, added the owner-id check, the
redirect fix and client-side validation, and skipped the unsaved-changes
warning because it wasn't worth the time.

Goal: migration
Prompt: Read docs/schema.md, app/models.py and the latest migration (a886ce47a837)
first. If anything below conflicts with them, STOP and tell me before coding.

Task: add two new tables, as SQLAlchemy 2.0 models in app/models.py and in
ONE new Alembic migration (down_revision must be a886ce47a837). Do not edit
any migration that has already been applied. Do not apply the migration,
do not connect to Neon, do not commit.

1. requisition_approvers (which approvers are assigned to a requisition)
   - requisition_id: FK to requisitions.id, ON DELETE CASCADE, NOT NULL
   - approver_id: FK to users.id, ON DELETE RESTRICT, NOT NULL
   - composite PRIMARY KEY (requisition_id, approver_id)
   - an index on approver_id (for "assigned to me" queries)
   - no other columns

2. receipts (goods received against a line item; these are history and
   must never be deleted)
   - id: integer primary key
   - line_item_id: FK to line_items.id, ON DELETE RESTRICT, NOT NULL
   - quantity: integer NOT NULL, CHECK quantity > 0
     (name the constraint ck_receipts_quantity_positive)
   - recorded_by: FK to users.id, ON DELETE RESTRICT, NOT NULL
   - created_at: timestamptz NOT NULL, server default now()
   - an index on line_item_id

Rules:
- Add relationships only where they are useful (requisition ->
  assigned approvers, line item -> receipts) and use passive_deletes where
  the database does the deleting. Do not add any ORM operation that updates
  or deletes receipts.
- Do not change any existing table or constraint. The migration must
  contain ONLY these two tables and their indexes; if autogenerate
  produces any other change (for example constraint renames on existing
  tables), remove it and tell me.
- The model definitions and the migration must match exactly.
- The rule "an assigned user must have role approver" cannot be a CHECK
  across tables; note that it will be enforced in code.
- Update docs/schema.md with both tables, their constraints, and the
  cascade/restrict reasoning.
- When finished, show me the final constraint and index definitions for
  both tables and the PowerShell commands to apply and check the migration.

Changes I did: User model should expose the assigned-approver relationship only if useful and Preserve the existing line-item relationship configuration unless a change is strictly necessary. Ensure receipt history is never deleted through ORM cascades, and verify that the database RESTRICT constraint blocks deletion of a line item with receipts
Wrote the tests from the plan. 

## UI Improvement — Collapsible Timeline and Comments

On the existing Requisition Detail page, make the **Audit Timeline** and **Comments** sections collapsible using an accordion/dropdown-style interaction.

### Requirements

1. Keep Requisition Details, Line Items, and Assigned Approvers visible as they are currently.
2. Make only the Audit Timeline and Comments sections collapsible.
3. Both sections must be **collapsed by default** when the detail page opens.
4. Clicking a section heading or its chevron expands that section.
5. Clicking it again collapses the section.
6. Timeline and Comments must expand and collapse independently. Opening one must not automatically close the other.
7. Show a clear chevron indicator:
   - Down arrow when collapsed.
   - Up arrow when expanded.
8. Preserve all existing functionality:
   - Timeline entries, timestamps, actors, and event details.
   - Comment history.
   - Adding new comments.
   - Existing loading, error, and empty states.
   - Existing requester and approver permissions.
9. Use the existing React and CSS patterns. Keep the styling consistent with the current Requisition Detail page.
10. Make the section headings keyboard-accessible and provide appropriate expanded/collapsed accessibility attributes (`aria-expanded` and `aria-controls`).
11. Do not change backend APIs, schemas, permissions, database models, or existing functionality.
12. Do not introduce new dependencies.

### Scope restrictions

- Frontend changes only.
- Do not modify Requisition Details, Line Items, or Assigned Approvers behavior.
- Do not redesign the entire detail page.
- Do not add unrelated features.
- Do not commit changes.

### Verification

After implementation, verify:
- Both sections start collapsed.
- Each section expands and collapses independently.
- Timeline content displays correctly.
- Existing comments display correctly.
- New comments can still be submitted.
- The layout works on desktop and mobile.

Explain the changed files and verification results in plain language. Stop after implementation and wait for my review.
