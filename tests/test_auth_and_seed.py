from datetime import date
from decimal import Decimal

import pytest
from fastapi import Depends
from sqlalchemy import func, select

from app.main import app
from app.models import (
    AlertDismissal,
    LineItem,
    Receipt,
    Requisition,
    RequisitionApprover,
    RequisitionEvent,
    User,
)
from app.schemas.requisitions import LineItemCreate, RequisitionCreate
from app.security import create_token, require_approver, require_requester
from app.services.requisitions import add_line_item, create_requisition
from seed import DEMO_PASSWORD, DEMO_REQUISITIONS, seed_all, seed_users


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


def test_seed_all_creates_demo_requisitions_across_all_statuses_idempotently(db_session):
    """seed_all seeds 5 users and 7 demo requisitions across all 5 statuses idempotently."""
    first = seed_all(db_session)
    assert len(first["users"]["created"]) == 5
    assert len(first["users"]["skipped"]) == 0
    assert len(first["requisitions"]["created"]) == len(DEMO_REQUISITIONS) == 7
    assert len(first["requisitions"]["skipped"]) == 0

    requisitions = db_session.scalars(select(Requisition)).all()
    assert len(requisitions) == 7
    by_title = {req.title: req for req in requisitions}

    statuses = {req.status for req in requisitions}
    assert statuses == {"draft", "submitted", "approved", "ordered", "received"}
    assert all(req.archived_at is None for req in requisitions)
    assert db_session.scalar(select(func.count(AlertDismissal.id))) == 0

    line_items = db_session.scalars(select(LineItem)).all()
    assert len(line_items) == 14

    receipts = db_session.scalars(select(Receipt)).all()
    assert len(receipts) == 3

    demo5 = by_title["[DEMO-05] Safety PPE Restock"]
    assert demo5.status == "ordered"
    demo5_lines = {li.description: li for li in demo5.line_items}
    assert demo5_lines["Steel-Toe Work Boots"].received_qty == 6
    assert demo5_lines["Cut-Resistant Gloves (Box)"].received_qty == 0

    demo7 = by_title["[DEMO-07] Automated Optical Inspection Unit"]
    assert demo7.status == "received"
    assert demo7.received_at is not None
    assert all(li.received_qty == li.ordered_qty for li in demo7.line_items)

    assignments = db_session.scalars(select(RequisitionApprover)).all()
    assert len(assignments) == 5

    events = db_session.scalars(select(RequisitionEvent)).all()
    event_types = {ev.event_type for ev in events}
    assert {"created", "updated", "status_change", "receipt"}.issubset(event_types)

    # Create a custom non-demo requisition to confirm rerunning seed_all preserves existing data
    requester1 = db_session.scalar(select(User).where(User.email == "requester1@demo.com"))
    custom = create_requisition(
        db_session,
        RequisitionCreate(
            title="Custom Existing Requisition",
            vendor_name="Custom Vendor",
            department="Finance",
            needed_by=date.today(),
        ),
        requester1,
    )
    add_line_item(
        db_session,
        custom.id,
        LineItemCreate(description="Custom Item", ordered_qty=2, unit_price=Decimal("50.00")),
        requester1,
    )

    second = seed_all(db_session)
    assert len(second["users"]["created"]) == 0
    assert len(second["users"]["skipped"]) == 5
    assert len(second["requisitions"]["created"]) == 0
    assert len(second["requisitions"]["skipped"]) == 7

    assert db_session.scalar(select(func.count(User.id))) == 5
    assert db_session.scalar(select(func.count(Requisition.id))) == 8
    assert db_session.scalar(select(func.count(LineItem.id))) == 15
    assert db_session.scalar(select(func.count(Receipt.id))) == 3
    assert db_session.scalar(select(func.count(RequisitionEvent.id))) == len(events) + 2
    refreshed_custom = db_session.get(Requisition, custom.id)
    assert refreshed_custom is not None
    assert refreshed_custom.title == "Custom Existing Requisition"
    assert refreshed_custom.status == "draft"
