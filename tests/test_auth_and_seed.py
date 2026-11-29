import pytest
from fastapi import Depends
from sqlalchemy import select

from app.main import app
from app.models import User
from app.security import create_token, require_approver, require_requester
from seed import seed_users, DEMO_PASSWORD


# Temporary dummy routes attached to the app to verify role guards via HTTP requests
@app.get("/test-guard/requester")
def _protected_requester_route(user: User = Depends(require_requester)):
    return {"message": "ok", "user": user.email, "role": user.role}


@app.get("/test-guard/approver")
def _protected_approver_route(user: User = Depends(require_approver)):
    return {"message": "ok", "user": user.email, "role": user.role}


def test_seed_idempotency_creates_exactly_five_users(db_session):
    """Running seed logic once creates 5 users; running twice leaves exactly 5 users."""
    first_run = seed_users(db_session)
    assert len(first_run["created"]) == 5
    assert len(first_run["skipped"]) == 0

    second_run = seed_users(db_session)
    assert len(second_run["created"]) == 0
    assert len(second_run["skipped"]) == 5

    users = db_session.scalars(select(User)).all()
    assert len(users) == 5

    roles = {u.email: u.role for u in users}
    assert roles["requester1@demo.com"] == "requester"
    assert roles["requester2@demo.com"] == "requester"
    assert roles["lead@demo.com"] == "approver"
    assert roles["head@demo.com"] == "approver"
    assert roles["ceo@demo.com"] == "approver"


def test_login_success(client, db_session):
    """Valid credentials return an 8-hour access token and user info."""
    seed_users(db_session)

    response = client.post(
        "/auth/login",
        json={"email": "requester1@demo.com", "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "requester1@demo.com"
    assert data["user"]["role"] == "requester"


def test_login_uppercase_email(client, db_session):
    """Email is case-insensitive during login."""
    seed_users(db_session)

    response = client.post(
        "/auth/login",
        json={"email": "  REQUESTER1@DEMO.COM  ", "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["email"] == "requester1@demo.com"


def test_login_wrong_password_returns_401(client, db_session):
    """Wrong password returns 401 with generic error message."""
    seed_users(db_session)

    response = client.post(
        "/auth/login",
        json={"email": "requester1@demo.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_unknown_email_returns_identical_401_message(client, db_session):
    """Unknown email returns identical 401 message to prevent user enumeration."""
    seed_users(db_session)

    wrong_pwd_resp = client.post(
        "/auth/login",
        json={"email": "requester1@demo.com", "password": "wrong-password"},
    )
    unknown_email_resp = client.post(
        "/auth/login",
        json={"email": "nobody@demo.com", "password": DEMO_PASSWORD},
    )

    assert unknown_email_resp.status_code == 401
    assert unknown_email_resp.json()["detail"] == wrong_pwd_resp.json()["detail"]


def test_get_me_without_token_returns_401(client):
    """GET /me without authorization header returns 401."""
    response = client.get("/me")
    assert response.status_code == 401
    assert "Missing authentication token" in response.json()["detail"]


def test_get_me_with_token_returns_profile(client, db_session):
    """GET /me with valid Bearer token returns authenticated user profile."""
    seed_users(db_session)

    login_resp = client.post(
        "/auth/login",
        json={"email": "lead@demo.com", "password": DEMO_PASSWORD},
    )
    token = login_resp.json()["access_token"]

    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "lead@demo.com"
    assert data["role"] == "approver"
    assert data["approval_limit"] == "5000.00"


def test_role_guard_requester_hitting_approver_route_returns_403(client, db_session):
    """A requester attempting to access an approver-only dependency gets 403."""
    seed_users(db_session)

    requester = db_session.scalar(select(User).where(User.email == "requester1@demo.com"))
    token = create_token(requester.id, requester.role)

    # Requester hits approver route -> 403
    resp = client.get(
        "/test-guard/approver",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "Requires approver role"

    # Requester hits requester route -> 200
    resp_ok = client.get(
        "/test-guard/requester",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_ok.status_code == 200


def test_role_guard_approver_hitting_requester_route_returns_403(client, db_session):
    """An approver attempting to access a requester-only dependency gets 403."""
    seed_users(db_session)

    approver = db_session.scalar(select(User).where(User.email == "head@demo.com"))
    token = create_token(approver.id, approver.role)

    # Approver hits requester route -> 403
    resp = client.get(
        "/test-guard/requester",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "Requires requester role"

    # Approver hits approver route -> 200
    resp_ok = client.get(
        "/test-guard/approver",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_ok.status_code == 200
