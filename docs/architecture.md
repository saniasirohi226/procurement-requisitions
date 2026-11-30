# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- What are the moving pieces, and how do they talk to each other?
- Where does each piece run?
- What is the request path for one representative user action, end to end?
- What did you decide *not* to build, and why?
## Moving pieces
- Browser: React app (Vercel), planned
- API: FastAPI on Render
- Database: PostgreSQL on Neon

## How they talk
Browser -> HTTPS/JSON (JWT token) -> FastAPI -> SQLAlchemy -> Postgres. Secrets (DATABASE_URL) are environment variables, never in the repo.

## Current state (S1)
Only /health exists: it runs SELECT 1 against Neon and returns ok.

## Request path for one action (to fill in during S4)
e.g. "approver approves a requisition": ...

## Deliberately not building
Stretch ideas (email notifications, budgets, multi-level chains).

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
- api/client.js: every request goes through it; it adds the token, turns server
  errors (string or list) into one message, and logs out on 401.
- AuthContext: the logged-in user and role.
- Pages: requisition list, form (create and edit), detail.
- Buttons are hidden by role for convenience, but the server enforces
  permissions.