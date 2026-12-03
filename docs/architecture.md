# Architecture

## Moving pieces

- **Frontend:** React + Vite single-page application, deployed on Vercel.
- **Backend API:** FastAPI, deployed on Render. The code is organized into routers (`app/routers/`), services (`app/services/`), schemas (`app/schemas/`), models (`app/models.py`), and database configuration.
- **Database:** PostgreSQL, hosted on Neon.
- **Database migrations:** Alembic manages schema changes.
- **Authentication:** JWT-based authentication with requester and approver roles.

## How the pieces communicate

The browser communicates with the FastAPI backend over HTTPS using JSON requests. Authenticated requests include a Bearer JWT in the `Authorization` header.

The backend validates requests, applies business rules through service functions, and uses SQLAlchemy 2.0 to read from and write to PostgreSQL.

Configuration and secrets are supplied through environment variables:
- Frontend: `VITE_API_URL`
- Backend: `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS`

Secrets and environment-specific configuration are not committed to the repository.

## Where each piece runs

- **Browser:** Runs the React application served by Vercel.
- **Frontend hosting:** Vercel builds and deploys the Vite application.
- **Backend hosting:** Render runs the FastAPI application.
- **Database hosting:** Neon hosts the PostgreSQL database.
- **Local development:** The frontend and backend can also run locally, using environment-specific configuration.

## Main application responsibilities

### Authentication and roles
- Login through `POST /auth/login`.
- Load the authenticated user's profile through `GET /me`.
- Requester and approver permissions are enforced by the backend.
- Approver-only user listing and approval limits are supported.

### Requisitions and line items
- Requesters can create and edit their own draft requisitions.
- Requisitions support line items, server-calculated totals, archiving, and restoration.
- Search, filtering, sorting, and pagination are handled by the backend.
- Requester and approver visibility rules are enforced server-side.

### Requisition lifecycle
- Supported statuses: Draft, Submitted, Approved, Ordered, and Received.
- Approvers can approve or reject submitted requisitions, subject to approval limits and assignment rules.
- Rejection requires a reason and returns the requisition to Draft.
- Ordering and receiving are approver-only actions.
- Partial receipts are recorded, and a requisition becomes Received when all line items are fully received.
- Lifecycle operations use row locking and version updates to protect concurrent changes.

### Approver assignments
- Approvers can assign or remove other approvers from a requisition.
- When assignments exist, only assigned approvers can approve or reject.
- When no assignments exist, any approver can approve or reject.

### Dashboard, bulk actions, and CSV
- The dashboard displays approval counts, open commitments, overdue requisitions, department breakdowns, status breakdowns, and weekly receiving trends.
- Bulk approval processes requisitions independently and reports individual outcomes.
- CSV export provides open commitment information, including vendor, total, and needed-by date.

### Timeline, comments, and overdue alerts
- Requisition events provide an audit timeline of important actions.
- Comments are stored as events and cannot be edited or deleted through the application.
- Overdue alerts identify ordered requisitions with outstanding quantities past their needed-by date.
- Approvers can dismiss alerts. An alert can become eligible to appear again if the needed-by date changes and the requisition later becomes overdue again.

## Request path: approving a requisition

1. An approver clicks **Approve** in the React application.
2. The frontend API client sends `POST /requisitions/{id}/approve` with the Bearer JWT.
3. FastAPI authenticates the user, checks the approver role, validates the request, and obtains a database session.
4. The router calls the lifecycle service in `app/services/lifecycle.py`.
5. The service checks requisition visibility, locks the requisition row, and verifies its status, archive state, approval limit, and approver assignment eligibility.
6. If validation succeeds, the service updates the requisition status, increments its version, and records an audit event.
7. The transaction is committed, and the updated requisition is returned to the frontend.

The same separation of responsibilities applies to other actions: routers handle HTTP, schemas validate input and output, and services enforce business rules and manage database operations.

## Frontend structure

- `api/client.js`: Centralized API client that attaches authentication tokens and handles API errors.
- `AuthContext`: Maintains the authenticated user's profile and role.
- **Pages:** Login, dashboard, requisition list, draft creation/editing, requisition details, and overdue alerts.
- **Components:** Navigation, requisition forms, line items, assigned approvers, audit timeline, comments, and reusable UI elements.

The frontend hides actions that are unavailable to a user based on role, ownership, or requisition status. These checks improve usability; the backend remains responsible for enforcing permissions.

## Deployment architecture

Browser → React + Vite on Vercel → FastAPI on Render → PostgreSQL on Neon.

- Vercel builds and serves the frontend.
- `VITE_API_URL` configures the backend address used by the frontend.
- Render runs the FastAPI backend.
- Backend environment variables configure the database, JWT security, and allowed frontend origins.
- Alembic migrations manage database schema changes.

## Deliberately not built

The project focuses on the required procurement and requisition workflows rather than additional enterprise features.

The following were left out:
- Email and push notifications.
- Department budget management.
- Multi-level approval chains.
- Vendor catalog and purchase-order integrations.
- External ERP or accounting integrations.

These features could be added later, but were outside the scope of the implemented requirements and time limitations.