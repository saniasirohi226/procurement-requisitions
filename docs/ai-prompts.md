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