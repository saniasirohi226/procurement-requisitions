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
| received_at | timestamp | set when it becomes Received (weekly chart) |
| version | int | optimistic locking |
| created_at, updated_at | timestamp | |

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
| requisition_id | FK | |
| approver_id | FK -> users | |
| | | primary key on both columns |

## receipts
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| line_item_id | FK | |
| quantity | int | CHECK > 0 |
| recorded_by | FK -> users | |
| created_at | timestamp | |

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
- **Event ordering:** Retrieve history chronologically using `ORDER BY created_at ASC, id ASC`. Current indexes (`ix_requisition_events_requisition_id`, `ix_requisition_events_created_at`) are sufficient for now; no composite index yet.
- **JSON serialization in `changes`:** Monetary values must be stored as decimal strings (e.g. `"45000.00"`), never floats. Dates must be ISO-formatted strings (`YYYY-MM-DD`), and timestamps must be ISO-formatted strings.
- **Transaction atomicity:** Every business mutation and its corresponding `requisition_events` insert must be committed in the same database transaction; if either fails, both roll back.
- **Append-only protection:** No API or ORM update/delete operations on `requisition_events`. `requisition_id` and `actor_id` both use `ON DELETE RESTRICT` (and `Requisition.events` uses `passive_deletes="all"` with no delete-orphan cascade). No PostgreSQL trigger is added at this stage.

## alert_dismissals
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| requisition_id | FK | |
| approver_id | FK -> users | |
| needed_by_snapshot | date | the needed_by at dismissal time |
| created_at | timestamp | |
| | | unique on (requisition_id, approver_id) |

An alert is hidden only while the requisition's current needed_by equals
the snapshot. If the date changes and passes again, it shows again.

## Relationships
- One-to-many: user -> requisitions, requisition -> line_items,
  line_item -> receipts, requisition -> comments, requisition -> events
- Many-to-many: requisitions <-> approvers (requisition_approvers)

## In the database vs in code
- Database: unique email, foreign keys, quantity > 0, price >= 0,
  received_qty <= ordered_qty, allowed status values.
- Code: roles and ownership, status transitions, approval-limit check,
  rejection requires a reason, lines editable only in Draft.

## Denormalised on purpose
line_items.received_qty duplicates the sum of that line's receipts so
"fully received?" is a simple comparison. Both are updated in one
transaction.

## What breaks first at 100x
- List sorting by total (aggregates over line_items). Fix: indexes or a
  cached total.
- Text search on title/vendor. Fix: trigram or full-text index.
- requisition_events growth. Fix: index on requisition_id, paginate.

## Changes after the first draft (applied in migration a886ce47a837)
- Removed "rejected" from statuses (rejection is an event).
- requisition_events became generic: entity_type (NOT NULL), JSONB changes,
  and extra event types (rejection, needed_by_extended).
- A check requires a non-blank reason for rejection events.
- Lines cascade-delete with their requisition, but events use RESTRICT, so a
  requisition with history can never be deleted. Archiving is how things are
  hidden.