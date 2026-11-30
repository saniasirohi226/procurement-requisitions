# Decisions

Log the decisions that actually shaped this codebase — the ones where a real alternative existed and
you picked one. At least five entries. For each: what you chose, what you rejected, and why. At least
one entry must be a decision you later reversed — say what changed your mind. It can be any entry
below, not necessarily the last one; add a **Later reversed:** line to whichever one it is.

## Decision 1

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

## Decision 2
approval_limit IS NULL OR approval_limit >= 0 beacuse zero/positive limits are enforced in the DB
- **Chose:**
- **Rejected:**
- **Why:**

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
