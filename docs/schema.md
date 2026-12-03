# Schema

Answer each of these, in your own words.

- Table by table: what columns and types does each one have?
- Which relationships are one-to-many, and which are many-to-many?
- Which constraints are enforced by the database, and which by application code — and why did you draw the line there?
- What did you deliberately denormalise?
- What would break first if this had 100x the data?


## (Session 1, will evolve)
Tables: users, requisitions, line_items, requisition_approvers (many-to-many), receipts, comments, requisition_events (append-only), alert_dismissals.
Money columns: NUMERIC(14,2). No stored total on requisitions.

## In the database vs in code
DB: unique email, foreign keys, quantity > 0, price >= 0, received <= ordered. 
Code: roles, ownership, status transitions, approval limits.

## Denormalised on purpose
line_items.received_qty duplicates the sum of receipts, to make "fully received?" a simple comparison.

## What breaks first at 100x
List sorting by total, text search on title/vendor, the events table.
Fixes: indexes, trigram/full-text search, paginating the timeline.
# Schema

Money columns are NUMERIC(14,2). No total is stored on requisitions; the
server computes it as the sum of quantity x unit price.

## users
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| email | text | unique, not null |
| password_hash | text | not null |
| role | text | 'requester' or 'approver' |
| approval_limit | NUMERIC(14,2) | null for requesters; higher limit = higher approver |

## requisitions
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| owner_id | FK -> users | the requester who owns it |
| title | text | |
| vendor_name | text | |
| department | text | |
| needed_by | date | |
| status | text | draft, submitted, approved, ordered, received |
| archived_at | timestamp | null = not archived |
| received_at | timestamp | set once when `ordered -> received` completes (weekly chart) |
| version | int | starts at 1; incremented on every status transition (`_apply_transition`) |
| created_at, updated_at | timestamp | |

Derived fields (never stored as DB columns):
- `total`: computed in SQL as `COALESCE(SUM(ordered_qty * unit_price), 0.00)`.
- `is_overdue`: derived in Python (`app/services/overdue.py`) and in SQL via `EXISTS` — true only when `status = 'ordered'`, `needed_by < current UTC date`, and at least one line has `received_qty < ordered_qty`.

## line_items
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| requisition_id | FK -> requisitions | |
| description | text | |
| ordered_qty | int | CHECK > 0 |
| unit_price | NUMERIC(14,2) | CHECK >= 0 |
| received_qty | int | default 0, CHECK >= 0 AND <= ordered_qty |

## requisition_approvers (many-to-many)
| Column | Type | Notes |
|---|---|---|
| requisition_id | int, FK -> requisitions | NOT NULL, ON DELETE CASCADE |
| approver_id | int, FK -> users | NOT NULL, ON DELETE RESTRICT |
| | | composite PK (`requisition_id`, `approver_id`); index `ix_requisition_approvers_approver_id` on `approver_id` |

- **Cascade vs. restrict:** `requisition_id` uses `ON DELETE CASCADE` because approver assignments belong to that requisition and should disappear if the requisition itself is deleted; `approver_id` uses `ON DELETE RESTRICT` so an assigned user cannot be deleted while referenced.
- **Role enforcement:** PostgreSQL CHECK constraints cannot reference `users.role`, so the rule that an assigned user must have `role = 'approver'` is enforced in application code.
- **Relationships & queries:** `Requisition.assigned_approvers` maps the many-to-many link through `requisition_approvers` with `passive_deletes=True` (no reverse collection on `User`). Detail views load `assigned_approvers` (`id`, `email`) in one `JOIN` query; `assigned_to_me=true` list queries filter with an `EXISTS` subquery against `ix_requisition_approvers_approver_id` so multi-approver requisitions never appear twice. Assignment changes record an `updated` event on `requisition` atomically; idempotent no-ops write no row and no event.

## receipts
| Column | Type | Notes |
|---|---|---|
| id | PK | integer primary key |
| line_item_id | int, FK -> line_items | NOT NULL, ON DELETE RESTRICT |
| quantity | int | NOT NULL, CHECK `quantity > 0` (`ck_receipts_quantity_positive`) |
| recorded_by | int, FK -> users | NOT NULL, ON DELETE RESTRICT |
| created_at | timestamptz | NOT NULL, server default `now()` |
| | | index `ix_receipts_line_item_id` on `line_item_id` |

- **Append-only / restrict reasoning:** `receipts` is permanent receiving history and must never be deleted (no update/delete ORM or API operations). Both `line_item_id` and `recorded_by` use `ON DELETE RESTRICT` (and `LineItem.receipts` uses `passive_deletes="all"` with no delete cascade) so a line item or user with recorded receipts can never be deleted.

## comments
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| requisition_id | FK | |
| author_id | FK -> users | |
| body | text | |
| created_at | timestamp | |

## requisition_events (append-only timeline)
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| requisition_id | FK -> requisitions | ON DELETE RESTRICT |
| actor_id | FK -> users | ON DELETE RESTRICT |
| event_type | text | created, updated, deleted, status_change, rejection, receipt, comment, archived, restored, needed_by_extended |
| entity_type | text | not null; 'requisition' or 'line_item' |
| old_status | text | null if not a status change |
| new_status | text | a rejection is old=submitted, new=draft |
| reason | text | required (non-blank) for rejection |
| changes | JSONB | nullable; field diffs (`{"field": {"old": ..., "new": ...}}`) or entity snapshots |
| created_at | timestamp | |

Audit-history rules:
- **Created & deleted snapshots:** Requisition creation uses `event_type="created"` and `entity_type="requisition"`; line-item creation uses `event_type="created"` and `entity_type="line_item"`. In both cases, `changes` stores the initial snapshot of the created entity. Line-item deletion (`event_type="deleted"`, `entity_type="line_item"`) stores the deleted item's snapshot in `changes`.
- **Lifecycle, receipt, assignment & needed-by events:** Status transitions record `event_type="status_change"` (or `"rejection"` with non-blank `reason`) on `entity_type="requisition"`. Line receipts record `event_type="receipt"` on `entity_type="line_item"` (`{"line_item_id", "quantity", "received_qty": {"old", "new"}}`). Needed-by extensions record `event_type="needed_by_extended"` (`{"needed_by": {"old", "new"}}`) and approver assignment/removal records `event_type="updated"` (`assigned_approver_ids: {"old", "new"}`) on `entity_type="requisition"`.
- **Event ordering:** Retrieve history chronologically using `ORDER BY created_at ASC, id ASC`. Current indexes (`ix_requisition_events_requisition_id`, `ix_requisition_events_created_at`) are sufficient for now; no composite index yet.
- **JSON serialization in `changes`:** Monetary values must be stored as decimal strings (e.g. `"45000.00"`), never floats. Dates must be ISO-formatted strings (`YYYY-MM-DD`), and timestamps must be ISO-formatted strings.
- **Transaction atomicity:** Every business mutation and its corresponding `requisition_events` insert must be committed in the same database transaction; if either fails, both roll back.
- **Append-only protection:** No API or ORM update/delete operations on `requisition_events`. `requisition_id` and `actor_id` both use `ON DELETE RESTRICT` (and `Requisition.events` uses `passive_deletes="all"` with no delete-orphan cascade). No PostgreSQL trigger is added at this stage.

## alert_dismissals
| Column | Type | Notes |
|---|---|---|
| id | PK | integer primary key |
| requisition_id | int, FK -> requisitions | NOT NULL, ON DELETE CASCADE |
| approver_id | int, FK -> users | NOT NULL, ON DELETE RESTRICT |
| needed_by_snapshot | date | NOT NULL; the requisition's `needed_by` at dismissal time |
| created_at | timestamptz | NOT NULL, server default `now()` |
| | | UNIQUE (`requisition_id`, `approver_id`) named `uq_alert_dismissals_requisition_approver`; index `ix_alert_dismissals_approver_id` on `approver_id` |

- **Snapshot reappearance:** An alert is hidden for that approver only while `needed_by_snapshot` equals the requisition's current `needed_by` date. If `needed_by` is extended and becomes overdue again, the alert reappears automatically.
- **Cascade vs. restrict & code enforcement:** `requisition_id` uses `ON DELETE CASCADE` and `approver_id` uses `ON DELETE RESTRICT`. Because cross-table CHECK constraints cannot verify user roles or assignments, the rule that the user must have `role = 'approver'` and be assigned to that requisition is enforced in application code.

## Relationships
- One-to-many: user -> requisitions, requisition -> line_items,
  line_item -> receipts, requisition -> comments, requisition -> events
- Many-to-many: requisitions <-> approvers (`requisition_approvers`; mapped on `Requisition.assigned_approvers` without adding a collection on `User`)

## In the database vs in code
- Database: unique email, foreign keys, quantity > 0 (`ordered_qty` and receipt `quantity`), price >= 0,
  received_qty <= ordered_qty, allowed status values, rejection requires a non-blank reason (`ck_requisition_events_rejection_reason`).
- Code: roles and ownership (including verifying an assigned user has `role = 'approver'`), status transitions, approval-limit check,
  assigned-approver eligibility, remaining receipt quantity (`ordered_qty - received_qty`), needed-by strictly later extension,
  rejection reason validation (validated in code too for a friendly 422), lines editable only in Draft.

## Denormalised on purpose
line_items.received_qty duplicates the sum of that line's receipts so
"fully received?" is a simple comparison. Both are updated in one
transaction.

## What breaks first at 100x
- List sorting by total (aggregates over line_items). Fix: indexes or a
  cached total.
- Text search on title/vendor. Fix: trigram or full-text index.
- requisition_events growth. Fix: index on requisition_id, paginate.

## Changes after the first draft (applied in migrations a886ce47a837 and 3c1a0b615669)
- Removed "rejected" from statuses (rejection is an event).
- requisition_events became generic: entity_type (NOT NULL), JSONB changes,
  and extra event types (rejection, needed_by_extended).
- A check requires a non-blank reason for rejection events.
- Lines cascade-delete with their requisition, but events use RESTRICT, so a
  requisition with history can never be deleted. Archiving is how things are
  hidden.
- Added `requisition_approvers` (composite PK, `ON DELETE CASCADE` from `requisitions`, `ON DELETE RESTRICT` from `users`) and append-only `receipts` (`ON DELETE RESTRICT` from `line_items` and `users`, `ck_receipts_quantity_positive`) in migration `3c1a0b615669`.
- Added `alert_dismissals` (`uq_alert_dismissals_requisition_approver`, `ix_alert_dismissals_approver_id`, `ON DELETE CASCADE` from `requisitions`, `ON DELETE RESTRICT` from `users`) in migration `7b4e2d9c1f0a`.