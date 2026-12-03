# Decisions

This document records the important technical and product decisions that shaped the Procurement & Purchase Requisitions application. Each entry explains what was chosen, what alternatives were rejected, and why.

## 1. Backend framework: FastAPI

- **Chose:** FastAPI with separate routers, schemas, services, and models.
- **Rejected:** Django because its additional built-in conventions and abstractions were unnecessary for this project. Rejected Flask because it would require more manual setup.
- **Why:** FastAPI keeps request validation, HTTP handling, and business logic explicit and makes it easier to test individual responsibilities.

## 2. PostgreSQL on Neon

- **Chose:** PostgreSQL hosted on Neon.
- **Rejected:** SQLite as the primary database.
- **Why:** The application needs reliable transactions, exact numeric money values, JSONB event data, foreign keys, and database constraints. PostgreSQL also provides a consistent database between development, testing, and deployment.

## 3. Money uses Decimal and NUMERIC(14,2)

- **Chose:** Python `Decimal` and PostgreSQL `NUMERIC(14,2)`. Money is serialized as a string in API responses.
- **Rejected:** Floating-point values for monetary calculations.
- **Why:** Floating-point arithmetic can introduce rounding errors. Exact decimal values are important for requisition totals and approval-limit checks.

## 4. Requisition totals are calculated, not stored

- **Chose:** Calculate totals from line items using quantity multiplied by unit price.
- **Rejected:** Maintaining a separate stored total on each requisition.
- **Why:** A stored total could become inconsistent when line items change. Calculating it from the source data keeps the total authoritative. The trade-off is that sorting and filtering by total require aggregate queries.

## 5. Rejection is an event, not a permanent status

- **Chose:** Rejection moves a requisition from Submitted back to Draft and records a rejection event containing the reason.
- **Rejected:** Keeping Rejected as a separate lifecycle status.
- **Why:** The required workflow specifies that rejected requisitions return to Draft. Recording the rejection as an event preserves the history without introducing an additional status.

## 6. Approval limits determine escalation

- **Chose:** An approver can approve only when the requisition total is within their approval limit. Requisitions exceeding that limit must be approved by an eligible higher-limit approver.
- **Rejected:** Allowing any approver to approve regardless of their limit, or automatically escalating approvals.
- **Why:** The backend must enforce financial authority. The application explains when a higher-limit approver is required instead of silently bypassing the limit.

## 7. Archiving is separate from the requisition lifecycle

- **Chose:** Archiving uses an `archived_at` field rather than introducing another status.
- **Rejected:** Treating Archived as a lifecycle status or deleting archived requisitions.
- **Why:** Archiving hides a requisition from normal views while preserving its data and history. Archived Ordered requisitions still count as open commitments because archiving does not cancel the commitment. Archived requisitions cannot undergo lifecycle actions.

## 8. Requester and approver visibility uses one shared rule

- **Chose:** Requesters see their own requisitions. Approvers see requisitions except other requesters' Drafts.
- **Rejected:** Giving approvers unrestricted visibility into every Draft, or returning `403` for every inaccessible requisition.
- **Why:** Drafts represent private requester work. Returning `404` for inaccessible requisitions also avoids revealing whether another user's private requisition exists.
- **Trade-off:** Approvers cannot archive another user's Draft because they cannot access it. This was accepted to preserve draft privacy.

## 9. Database constraints protect important data rules

- **Chose:** Enforce important data requirements through database constraints, including non-negative approval limits, valid quantities, and required relationships.
- **Rejected:** Relying exclusively on frontend or Python validation.
- **Why:** Database constraints protect the data even if a request bypasses the frontend or an application-level check is missed. For approval limits, `NULL` represents no configured limit, while zero and positive values are valid limits.

## 10. Validation at the API boundary; business rules in services

- **Chose:** Pydantic schemas validate request structure and input values. Service functions enforce permissions, lifecycle transitions, approval limits, and other business rules.
- **Rejected:** Putting all validation and business logic inside route handlers.
- **Why:** This separates HTTP concerns from application rules and allows service behavior to be tested without duplicating it across endpoints.

## 11. Changes and audit events share one transaction

- **Chose:** Service functions stage the data change and its audit event in the same database transaction, then commit once. `record_event` adds an event to the session but does not commit.
- **Rejected:** Committing the data change and event separately.
- **Why:** If either operation fails, both should roll back. This prevents a requisition change from being saved without its corresponding history entry.

## 12. Audit history uses one generic event table

- **Chose:** Store requisition history in `requisition_events`, using event types, JSONB change data, and dedicated status/reason fields where appropriate.
- **Rejected:** Creating a separate history table for every type of action.
- **Why:** A shared event table provides one source of history for creation, updates, lifecycle changes, receipts, assignments, and comments. JSONB accommodates different event details without requiring a new schema for every event type.
- **Trade-off:** Querying arbitrary fields inside JSONB is less straightforward than querying dedicated relational columns.
- **Integrity rule:** Events are treated as append-only by the application's write paths; this is not enforced by a database immutability trigger.

## 13. Requisition lifecycle operations use row locking

- **Chose:** Use `SELECT ... FOR UPDATE` when performing lifecycle mutations, together with version increments.
- **Rejected:** Allowing concurrent lifecycle requests to read and modify the same requisition without locking.
- **Why:** Two approvers or receiving requests could otherwise act on stale state. Locking serializes conflicting operations and helps keep status, quantities, and audit events consistent.

## 14. Receiving is recorded as individual receipt records

- **Chose:** Store each receipt as a separate record, update the line item's received quantity, and record the corresponding event.
- **Rejected:** Only overwriting the received quantity without retaining individual receipt records.
- **Why:** Individual records preserve a history of partial deliveries. A requisition remains Ordered while any quantity is outstanding and becomes Received only when every line item is fully received.
- **Additional rule:** Receipt quantities must be positive whole numbers and cannot exceed the remaining quantity.

## 15. Approver assignments control approval eligibility

- **Chose:** If a requisition has assigned approvers, only those approvers can approve or reject it. If no approvers are assigned, any approver may act, subject to their approval limit.
- **Rejected:** Requiring an assignment for every requisition or allowing assignments to bypass approval limits.
- **Why:** This supports both explicitly routed approvals and a fallback approval workflow.
- **Additional decisions:**
  - Assigning an already-assigned approver or removing a nonexistent assignment is idempotent and creates no duplicate row or audit event.
  - Actual assignment changes are logged.
  - Assignments can be changed on any visible, non-archived requisition, not only Submitted ones.
  - Assignments do not restrict ordering or receiving.
  - Assignment mutations lock the parent requisition first to serialize concurrent changes.

## 16. No-op updates do not create audit events

- **Chose:** If a PATCH request does not change any values, return the existing record without writing an event.
- **Rejected:** Recording an update event for every successful PATCH request.
- **Why:** The timeline should represent actual changes rather than requests that leave the data unchanged. Empty request bodies are rejected with `422`.

## 17. Pagination and sorting are controlled by the backend

- **Chose:** Default to page 1 with 20 items, cap page size at 100, and use a stable ID tie-breaker for sorting.
- **Rejected:** Returning the entire requisition table or allowing arbitrary sort fields.
- **Why:** Server-side limits protect the API from unnecessarily large requests. Stable sorting prevents records from moving unpredictably between pages.
- **Additional decisions:**
  - Visibility rules apply before user-selected filters.
  - Status sorting follows lifecycle order rather than alphabetical order.
  - Sort fields are whitelisted.
  - The total match count uses the same filters as the result query.
  - A page beyond the last page returns an empty result with the correct total.
  - The list query includes related information needed by the frontend to avoid N+1 queries.
  - ILIKE search was accepted for the current application size; a trigram index could be considered if search performance becomes a problem.

## 18. Tests use PostgreSQL, not SQLite

- **Chose:** Run tests against a separate PostgreSQL database configured through `TEST_DATABASE_URL`.
- **Rejected:** Using SQLite as a substitute for the production database.
- **Why:** PostgreSQL-specific features such as JSONB, numeric behavior, constraints, and transaction semantics could behave differently under SQLite.
- **Safety measure:** The test configuration checks that `TEST_DATABASE_URL` is not the same as `DATABASE_URL`.
- **Trade-off:** PostgreSQL-backed tests take longer to run, but provide more realistic coverage.

## 19. The frontend creates requisitions in two steps

- **Chose:** Create the requisition header first, then navigate to the edit page to add, edit, or remove line items through separate API calls.
- **Rejected:** Saving the header and all line items through one large frontend form submission.
- **Why:** The backend exposes separate operations for requisitions and line items. The two-step approach uses those existing endpoints and always displays the server-calculated total.
- **Trade-off:** It creates more API requests, but avoids duplicating total calculations in the browser.

## 20. Frontend permissions improve usability; backend permissions enforce security

- **Chose:** Hide or disable actions based on the user's role, ownership, requisition status, and archive state.
- **Rejected:** Treating hidden frontend buttons as sufficient authorization.
- **Why:** Frontend controls make the interface easier to use, but users can still call API endpoints directly. The backend independently validates every protected action.

## 21. API errors are normalized by the frontend client

- **Chose:** Use one centralized API client to attach authentication tokens and convert server errors into readable messages.
- **Rejected:** Handling raw response formats separately in every page.
- **Why:** The API returns different error structures, including string details for errors such as `403`, `404`, and `409`, and validation error arrays for `422`. Centralized handling keeps feedback consistent.

## 22. Plain CSS instead of a UI component library

- **Chose:** React with plain CSS.
- **Rejected:** Adding a component library for styling and layout.
- **Why:** The application has a focused interface and did not require the additional dependency or styling conventions of a UI framework. Plain CSS also provides direct control over the design.

## 23. Dashboard metrics are calculated with aggregate queries

- **Chose:** Calculate dashboard metrics on the backend using SQL aggregate queries.
- **Rejected:** Fetching all requisitions and calculating dashboard totals in the browser.
- **Why:** Aggregation in the database reduces the amount of data transferred and ensures the dashboard uses the same visibility and status rules as the rest of the application.
- **Additional decisions:** Archived requisitions are excluded from the status and overdue breakdowns where appropriate, while archived Ordered commitments and received records remain included in the relevant financial and historical metrics.

## 24. Bulk approval allows individual outcomes

- **Chose:** Process each requisition independently and return an outcome for each ID.
- **Rejected:** Failing the entire bulk request when one requisition cannot be approved.
- **Why:** One invalid, inaccessible, or over-limit requisition should not prevent other eligible requisitions from being approved.
- **Additional decisions:**
  - Bulk approval is approver-only.
  - The request accepts at most 50 IDs and removes duplicates.
  - It reuses the single-requisition approval logic.
  - Inaccessible requisitions are reported as `not_found` to avoid leaking their existence.

## 25. CSV export includes archived open commitments

- **Chose:** Export all Ordered requisitions, including archived ones, and identify archived records in the CSV.
- **Rejected:** Excluding archived requisitions from the export.
- **Why:** Archiving does not cancel an outstanding purchase commitment, so excluding archived Ordered requisitions could produce an incomplete commitments report.
- **Additional decisions:**
  - Export is approver-only.
  - Monetary values are decimal strings, without floating-point conversion or thousands separators.
  - A UTF-8 BOM improves Excel compatibility.
  - Potential formula-injection values are escaped.
  - The frontend downloads the file through the authenticated API client because a normal link cannot attach the Bearer token.

## 26. Comments are stored in the existing event table

- **Chose:** Store comments as `comment` events in `requisition_events`.
- **Rejected:** Maintaining a separate comments table.
- **Why:** Comments are part of the requisition's history, so storing them as events gives the timeline one source of truth and avoids a second history mechanism.
- **Additional decisions:**
  - Authenticated users who can view a requisition may comment on it.
  - Archived requisitions cannot receive new comments.
  - Comment bodies are trimmed and validated to contain 1–2000 characters.
  - Comments are stored as plain text, not rendered as HTML.
  - There are no edit or delete operations for comments.

## 27. Timeline and comments are separate collapsible sections

- **Chose:** Display Audit Timeline and Comments as independent collapsible sections on the requisition detail page, initially collapsed.
- **Rejected:** Combining both into one section or keeping both permanently expanded.
- **Why:** They serve different purposes: the timeline records system activity, while comments contain user discussion. Independent sections make the detail page easier to scan.

## 28. Overdue alert dismissals are stored separately from requisition history

- **Chose:** Use an `alert_dismissals` table with a requisition ID, approver ID, and the needed-by date at the time of dismissal.
- **Rejected:** Storing alert dismissals as requisition events or permanently suppressing an alert after its first dismissal.
- **Why:** Dismissal is a user's personal alert preference, not a change to the requisition itself. A separate table avoids adding irrelevant entries to the audit timeline.
- **Additional decisions:**
  - A unique constraint allows one dismissal per requisition and approver.
  - Dismissals hide an alert only while the current needed-by date matches the saved date.
  - If the needed-by date changes, the old dismissal no longer suppresses the alert. If the requisition becomes overdue again, the alert reappears.
  - Only an assigned approver can dismiss an alert.
  - The alert list and count share the same eligibility rules.
  - No scheduled background job is required because overdue status is derived from the requisition's current data.

## 29. Decisions later reversed

### Rejected status was removed

- **Initial decision:** The first schema included a separate `rejected` status.
- **Changed decision:** Rejection became an event that moves a requisition from Submitted back to Draft.
- **Why I changed my mind:** The required workflow explicitly stated that rejection returns the requisition to Draft. Keeping Rejected as a status would have contradicted the intended lifecycle and introduced unnecessary complexity.

### Comments table was replaced by comment events

- **Initial decision:** Comments were planned as a separate table.
- **Changed decision:** Comments were stored as `comment` events in the existing `requisition_events` table.
- **Why I changed my mind:** Comments are part of the requisition's history. Using the existing event table avoids maintaining two separate history systems and makes comments available through the same timeline endpoint.

### Rollback test session handling was changed

- **Initial decision:** The rollback test used the same database session as the application request.
- **Changed decision:** The test was changed to give each request its own database session, matching the application's request-scoped session behavior.
- **Why I changed my mind:** The shared session could still see uncommitted or otherwise misleading state, so it did not accurately prove that the transaction had rolled back. Using a separate session made the test reflect what another transaction would actually observe.

## 30. Deliberately not built

The project focuses on the required procurement and requisition workflows. The following features were left out to avoid expanding the scope:

- Email and push notifications.
- Department budget tracking and enforcement.
- Multi-level approval chains.
- Vendor catalogs and automated purchase-order integrations.
- External ERP and accounting integrations.
- Automated scheduled alert notifications.

These could be considered future enhancements, but were not necessary for the implemented requirements and also the time constraint.

## 31. UI redesign, Light/Dark themes, and pixel-art footer

- **Chose:** Redesigned the entire frontend using semantic CSS custom properties with dual **Evening** (light) and **Night** (dark) themes, an auth-aware Procurement Portal Hub on `/`, a global toast notification system (`window.notify`), an accessible mobile navigation drawer, and a seamless pixel-art `<canvas>` footer across every page.
- **Rejected:** Keeping the plain single-theme layout, adding Tailwind or a third-party UI library, or inserting mock dashboard cards and placeholders not backed by existing backend APIs.
- **Why:** The initial UI felt monotonous and empty. Introducing cohesive typography (`Space Grotesk`, `Geist`, `Geist Mono`), depth, subtle motion, both Light and Dark themes, and an illustrated footer gave the portal a warmer, more intentional visual identity while preserving every existing route, permission rule, and backend contract.
- **Additional decisions:**
  - **Light & Dark theme system:** Added an inline `<head>` pre-paint script that applies `'procurement-portal-theme'` from `localStorage` (falling back to OS `prefers-color-scheme`) to prevent theme flash, exposed `window.setSiteTheme(mode)` with cross-tab `storage` sync, updated `<meta name="theme-color">`, and converted all existing pages and status badges to theme tokens.
  - **Auth-aware Home & Dashboard:** Logged-out visitors see only the Procurement Portal hero with an isometric conveyor SVG backdrop; logged-in users see the dashboard mounted in `#dashboard-root` with KPIs (`GET /dashboard`), Pending Approvals (real `Approve` / inline `Reject` for approvers, no invented `"Hold"` button), Active Orders filter chips, Recent Activities (aggregated from real requisition timelines), and a requester-only `New Request` modal.
  - **Global pixel-art footer:** Rendered a 360×135 pixel scene on every page (logged-in and logged-out) with distinct Evening and Night palettes synced via `window.setFooterTheme` and a `MutationObserver` on `<html>`, a two-layer top dissolve into the page background (`mask-image` plus multi-stop overlay), responsive square-pixel aspect ratios (`360/113` on tablet/desktop, `360/135` on mobile), reduced-motion and off-screen pausing, and a continuous ground bar containing only real site links and computed copyright year.
  - **Global notifications:** Replaced ad-hoc inline `"Saved."` / success banners and `window.confirm` archive dialogs with the dependency-free `window.notify` stack (top-right, 5s auto-dismiss with hover/focus pause, max 3 visible with queueing).
