# Submission

## Links

- **GitHub repository:** https://github.com/saniasirohi226/procurement-requisitions
- **Live application:** https://procurement-requisitions-three.vercel.app
- **API:** https://procurement-requisitions-uawk.onrender.com
- **API health check:** https://procurement-requisitions-uawk.onrender.com/health

## Notes for the reviewer

Both the frontend and backend are hosted on free tiers. The backend may sleep after inactivity, so the first API request can take approximately 30–60 seconds to respond.

## Demo credentials

All demo accounts use the password: `Password123!`

| Role | Email | Approval Limit | Purpose |
|---|---|---:|---|
| Requester | `requester1@demo.com` | None | Primary requester |
| Requester | `requester2@demo.com` | None | Tests requester data isolation |
| Approver | `lead@demo.com` | $5,000.00 | Team Lead |
| Approver | `head@demo.com` | $50,000.00 | Department Head |
| Approver | `ceo@demo.com` | $250,000.00 | Executive |

## Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | React, Vite, CSS | Component-based UI and fast development |
| Backend | FastAPI, SQLAlchemy 2.0 | REST API, validation, and database operations |
| Database | PostgreSQL, Neon, Alembic | Relational data storage and schema migrations |
| Hosting | Vercel, Render | Frontend and backend deployment |

## Goal checklist

## Goal checklist

| # | Goal | Status | Notes |
|---|---|---|---|
| 1 | Accounts and roles | Done | Email/password authentication, requester and approver roles, server-side authorization, and approval limits. |
| 2 | Requisitions | Done | Create, edit, archive, restore, and extend needed-by dates with role-based restrictions. |
| 3 | Line items | Done | Add, edit, and remove line items; server-calculated totals and exact decimal pricing. |
| 4 | Requisition lifecycle | Done | Draft, Submitted, Approved, Ordered, and Received transitions, rejection with reason, and partial receiving. |
| 5 | Assigned approvers | Done | Assign and remove eligible approvers, with assigned-approver filtering and decision restrictions. |
| 6 | Finding requisitions | Done | Server-side search, filters, sorting, pagination, and total match counts. |
| 7 | Acting on many requisitions at once | Done | Individual bulk-approval results and CSV export of open commitments. |
| 8 | Dashboard | Done | Headline metrics, status and department breakdowns, and an eight-week receiving chart. |
| 9 | History you cannot rewrite | Done | Append-only audit timeline, receipt history, rejection reasons, and comments. |
| 10 | Overdue receipt alerts | Done | Overdue alerts, navigation count badge, approver dismissal, and alert reappearance after a needed-by date extension. |
## How much time did you actually spend?

4.5 days

## What would you do next, with another 12 hours?

With another 12 hours, I would focus on improving reliability, usability, and production readiness:

1. Add automated end-to-end tests covering the complete requisition lifecycle, including approval escalation, partial receipts, and overdue alert dismissal and reappearance.
2. Improve dashboard performance and verify aggregate calculations with larger datasets.
3. Improve frontend accessibility, responsive layouts, loading states, and error handling.
4. Add email notifications for pending approvals and overdue requisitions.
5. Review security, input validation, database indexes, and deployment configuration.

## What are you least happy with in this codebase, and why?

I am least happy with the limited end-to-end coverage of the application. Although the backend has automated tests for important business rules and API behavior, some complete user workflows still depend on manual browser verification. I also do not like the frontend UI/UX.

I would improve this by adding automated browser tests for requester and approver workflows, including approval limits, bulk approvals, receiving, comments, and overdue alerts. This would make regressions easier to catch and give greater confidence in the application as it evolves.
