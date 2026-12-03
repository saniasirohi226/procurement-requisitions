# Database Schema

This document describes the PostgreSQL schema used by the Procurement & Purchase Requisitions application, including its relationships, constraints, deliberate denormalisation, and expected scaling limitations.

All monetary values use `NUMERIC(14,2)`. Requisition totals are not stored; they are calculated from line items.

## 1. Tables and columns

### `users`

Stores application users and their roles.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | User identifier |
| `email` | Text | Unique, not null |
| `password_hash` | Text | Not null; stores a password hash |
| `role` | Text | `requester` or `approver` |
| `approval_limit` | NUMERIC(14,2) | Nullable; `NULL` means no configured limit |

**Rules:**
- Email addresses must be unique.
- Approval limits must be `NULL` or non-negative.
- Requester/approver role behavior and which users may perform particular actions are enforced in application code.

### `requisitions`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | Requisition identifier |
| `owner_id` | Integer, FK → `users.id` | Requester who owns the requisition |
| `title` | Text | Requisition title |
| `vendor_name` | Text | Vendor name |
| `department` | Text | Department |
| `needed_by` | Date | Expected delivery date |
| `status` | Text | `draft`, `submitted`, `approved`, `ordered`, or `received` |
| `archived_at` | Timestamp | `NULL` means not archived |
| `received_at` | Timestamp | Set when all items have been received |
| `version` | Integer | Starts at 1; incremented only when a status transition occurs |
| `created_at` | Timestamp | Creation time |
| `updated_at` | Timestamp | Last update time |

**Derived values (not stored as columns):**

- `total`: Calculated in SQL as the sum of `ordered_qty * unit_price`, using `COALESCE` to return zero when there are no line items.
- `is_overdue`: Derived from the requisition's status, needed-by date, and outstanding quantities. It is true when the requisition is Ordered, its needed-by date is before the current UTC date, and at least one line item has not been fully received.

**Version behavior:** The version increments inside `_apply_transition`, so it changes only when a requisition changes status. Partial receipts, needed-by extensions, draft edits, line-item edits, approver assignments, comments, and archive/restore operations do not increment it.

**Derived values (not stored as columns):**

- `total`: Calculated in SQL as the sum of `ordered_qty * unit_price`, using `COALESCE` to return zero when there are no line items.
- `is_overdue`: Derived from the requisition's status, needed-by date, and outstanding quantities. It is true when the requisition is Ordered, its needed-by date is before the current UTC date, and at least one line item has not been fully received.

### `line_items`

Stores the individual items belonging to a requisition.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | Line-item identifier |
| `requisition_id` | Integer, FK → `requisitions.id` | Parent requisition |
| `description` | Text | Item description |
| `ordered_qty` | Integer | Ordered quantity; CHECK greater than zero |
| `unit_price` | NUMERIC(14,2) | Unit price; CHECK greater than or equal to zero |
| `received_qty` | Integer | Defaults to zero; CHECK greater than or equal to zero and no greater than ordered quantity |

Line items can be added, edited, or removed only while the requisition is in Draft. This status restriction is enforced in application code.

### `requisition_approvers`

Junction table representing the many-to-many relationship between requisitions and approvers.

| Column | Type | Notes |
|---|---|---|
| `requisition_id` | Integer, FK → `requisitions.id` | Not null; `ON DELETE CASCADE` |
| `approver_id` | Integer, FK → `users.id` | Not null; `ON DELETE RESTRICT` |

**Constraints and indexes:**
- Composite primary key: `(requisition_id, approver_id)`.
- Index: `ix_requisition_approvers_approver_id` on `approver_id`.

The database ensures that both referenced records exist and prevents duplicate assignments. The application checks that the assigned user has the Approver role.

### `receipts`

Stores individual receiving records, preserving the history of partial deliveries.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | Receipt identifier |
| `line_item_id` | Integer, FK → `line_items.id` | Not null; `ON DELETE RESTRICT` |
| `quantity` | Integer | Not null; CHECK greater than zero |
| `recorded_by` | Integer, FK → `users.id` | Not null; `ON DELETE RESTRICT` |
| `created_at` | TIMESTAMPTZ | Not null; server default `now()` |

**Index:** `ix_receipts_line_item_id` on `line_item_id`.

Receipt records are treated as append-only. There are no application API or ORM operations to edit or delete them. The foreign keys prevent deletion of a referenced line item or user.

### `requisition_events`

Stores the requisition's audit history, including creation, updates, lifecycle actions, receipts, assignments, and comments.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | Event identifier |
| `requisition_id` | Integer, FK → `requisitions.id` | Not null; `ON DELETE RESTRICT` |
| `actor_id` | Integer, FK → `users.id` | Not null; `ON DELETE RESTRICT` |
| `event_type` | Text | Type of event |
| `entity_type` | Text | Not null; `requisition` or `line_item` |
| `old_status` | Text | Nullable; previous status |
| `new_status` | Text | Nullable; resulting status |
| `reason` | Text | Required and non-blank for rejection events |
| `changes` | JSONB | Nullable; stores snapshots or field changes |
| `created_at` | Timestamp | Event creation time |

**Event types include:**
- `created`
- `updated`
- `deleted`
- `status_change`
- `rejection`
- `receipt`
- `comment`
- `archived`
- `restored`
- `needed_by_extended`

**How event data is stored:**

- Requisition and line-item creation events store an initial snapshot in `changes`.
- Line-item deletion events preserve the deleted item's snapshot.
- Status transitions store the old and new statuses.
- Rejection events store the reason and the transition from Submitted to Draft.
- Receipt events store the line-item identifier, received quantity, and quantity change.
- Needed-by extension events store the old and new dates.
- Approver assignment changes store the old and new assigned approver IDs.
- Comment events store the comment body.

**Audit-history rules:**

- Events are retrieved chronologically using `ORDER BY created_at ASC, id ASC`.
- Monetary values inside JSONB are stored as decimal strings, not floating-point numbers.
- Dates and timestamps are stored as ISO-formatted strings in JSONB.
- The business mutation and its event are committed in the same transaction.
- No API or ORM update/delete operations are provided for events.
- `ON DELETE RESTRICT` protects referenced requisitions and users from deletion.

Append-only behavior is enforced through application write paths and relationship configuration. There is no database trigger preventing direct SQL updates or deletes.

**Indexes:**
- `ix_requisition_events_requisition_id`
- `ix_requisition_events_created_at`

### `alert_dismissals`

Stores an approver's dismissal of an overdue alert.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer, primary key | Dismissal identifier |
| `requisition_id` | Integer, FK → `requisitions.id` | Not null; `ON DELETE CASCADE` |
| `approver_id` | Integer, FK → `users.id` | Not null; `ON DELETE RESTRICT` |
| `needed_by_snapshot` | Date | Needed-by date when the alert was dismissed |
| `created_at` | TIMESTAMPTZ | Not null; server default `now()` |

**Constraints and indexes:**
- Unique constraint: `uq_alert_dismissals_requisition_approver` on `(requisition_id, approver_id)`.
- Index: `ix_alert_dismissals_approver_id` on `approver_id`.

A dismissal hides an alert only while the current requisition `needed_by` date matches `needed_by_snapshot`. If the date changes, the previous dismissal no longer suppresses the alert. The alert can therefore reappear when the requisition becomes overdue again.

The application checks that the user is an approver assigned to the requisition before allowing dismissal. Dismissals do not create requisition timeline events because they represent a user's alert preference, not a requisition change.

## 2. Relationships

### One-to-many

| Parent | Child | Relationship |
|---|---|---|
| User | Requisitions | One user can own multiple requisitions |
| User | Requisition events | One user can perform multiple recorded actions |
| User | Receipts | One user can record multiple receipts |
| User | Alert dismissals | One approver can dismiss multiple alerts |
| Requisition | Line items | One requisition can contain multiple line items |
| Requisition | Requisition events | One requisition can have multiple events |
| Line item | Receipts | One line item can have multiple partial receipts |

### Many-to-many

**Requisitions ↔ Approvers**

Implemented through `requisition_approvers`.

- A requisition can have multiple assigned approvers.
- An approver can be assigned to multiple requisitions.
- The composite primary key prevents duplicate assignments.

Comments do not have a separate table or relationship. They are stored as `comment` events in `requisition_events`.

## 3. Database constraints vs application rules

The database enforces rules that protect data integrity regardless of how a record is written. Application code handles rules that depend on the authenticated user, current workflow state, or multiple related records.

### Enforced by PostgreSQL

| Rule | Enforcement |
|---|---|
| Unique user email | Unique constraint |
| Valid foreign-key references | Foreign keys |
| Valid approval limit | CHECK: `NULL` or non-negative |
| Valid requisition status | CHECK: status must be `draft`, `submitted`, `approved`, `ordered`, or `received` |
| Positive ordered quantity | CHECK: `ordered_qty > 0` |
| Non-negative unit price | CHECK: `unit_price >= 0` |
| Valid received quantity | CHECK: `received_qty >= 0 AND received_qty <= ordered_qty` |
| Positive receipt quantity | CHECK: `quantity > 0` |
| No duplicate approver assignment | Composite primary key |
| No duplicate alert dismissal per approver/requisition | Unique constraint |
| Required rejection reason | CHECK constraint requiring a non-blank reason |
| Protection of referenced history | Foreign keys with `ON DELETE RESTRICT` |

### Enforced by application code

| Rule | Reason |
|---|---|
| Requester and approver permissions | Depends on the authenticated user's role |
| Requisition ownership and visibility | Depends on the requesting user and requisition owner |
| Lifecycle transitions | Depends on the current status and requested action |
| Approval limits | Requires comparing the requisition total with the approver's limit |
| Assigned-approver eligibility | Requires checking assignments and the acting user |
| Assigned user must have Approver role | Requires checking another table's role |
| Line items editable only in Draft | Depends on requisition status |
| Receipt cannot exceed remaining quantity | Requires comparing ordered and already received quantities |
| Needed-by extension must be later than the existing date | Requires comparing the old and new dates |
| Only assigned approvers can dismiss alerts | Requires checking the authenticated user and assignment |
| Archived requisitions cannot undergo lifecycle actions | Depends on the requisition's archive state |

The database also protects important numeric and relational rules as a second layer. The application provides user-friendly validation and enforces rules that cannot be expressed as ordinary row-level constraints.

## 4. Deliberate denormalisation

`line_items.received_qty` duplicates the sum of the line item's receipt records.

The receipt table already contains the individual quantities received, so the total could be calculated by summing receipts every time.

I chose to maintain `received_qty` directly on the line item because it makes remaining-quantity checks and completion checks straightforward:

`remaining_qty = ordered_qty - received_qty`

Both the receipt insertion and received-quantity update happen in the same transaction. This keeps the stored aggregate consistent with the receipt history when mutations go through the application.

The requisition total is deliberately not denormalised: it is calculated from the line items instead.

## 5. What would break first at 100× the data?

The application is designed for the current project scale. At substantially higher data volumes, the following areas would need attention.

### 1. Requisition list sorting and filtering

Calculating totals requires aggregation over line items. Sorting large result sets by calculated totals could become expensive.

**Possible improvements:**
- Review query plans and add indexes to frequently filtered columns.
- Consider a maintained total or summary table if aggregation becomes a measured bottleneck.
- Keep pagination and server-side filtering.

### 2. Text search

The current ILIKE search across requisition text fields may become slow as the dataset grows.

**Possible improvements:**
- Add PostgreSQL trigram indexes for substring search.
- Consider full-text search if search requirements become more advanced.

### 3. Audit event growth

`requisition_events` will grow continuously because it retains history.

**Possible improvements:**
- Add a composite index on `(requisition_id, created_at, id)` for timeline retrieval.
- Paginate timeline results instead of loading every event.
- Consider archival or partitioning only if retention and query volumes justify it.

### 4. Dashboard and overdue-alert queries

Dashboard metrics and overdue-alert calculations use aggregate queries, date comparisons, and related-table checks. Their cost will increase with the number of requisitions and line items.

**Possible improvements:**
- Inspect query plans and add targeted indexes.
- Avoid repeated queries for the same metrics.
- Introduce cached or pre-aggregated metrics if real usage demonstrates a need.

### 5. Concurrent lifecycle and receiving operations

Row locking protects correctness, but high contention on frequently updated requisitions could increase waiting time.

**Possible improvements:**
- Monitor lock waits and transaction duration.
- Keep transactions short.
- Review locking and query patterns before introducing more complex concurrency mechanisms.

## 6. Schema evolution

The schema evolved as the application requirements became clearer. Important changes were introduced through Alembic migrations.

- Removed the separate `rejected` status; rejection is now an event that returns a requisition to Draft.
- Changed `requisition_events` into a generic event table using `entity_type` and JSONB `changes`.
- Added a database check requiring a non-blank reason for rejection events.
- Protected requisition history using `ON DELETE RESTRICT` on event references.
- Added the `requisition_approvers` many-to-many table.
- Added append-only receipt records with restrictive foreign keys.
- Added `alert_dismissals` with a unique requisition/approver constraint and needed-by snapshot.

**Relevant migrations:**
- `a886ce47a837`
- `3c1a0b615669`
- `7b4e2d9c1f0a`

The current schema has no separate `comments` table. Comments are stored in `requisition_events`.