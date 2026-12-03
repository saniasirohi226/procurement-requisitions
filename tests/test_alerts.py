from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import event, select

from app.models import (
    AlertDismissal,
    LineItem,
    Requisition,
    RequisitionApprover,
    RequisitionEvent,
    User,
)
from app.services import overdue as overdue_service
from tests.conftest import TEST_PASSWORD_HASH


def _seed_requisition(
    db_session,
    *,
    owner_id: int,
    title: str,
    vendor_name: str = "Acme Industrial",
    department: str = "Operations",
    needed_by: date = date(2026, 12, 5),
    status: str = "ordered",
    version: int = 4,
    archived_at: datetime | None = None,
    received_at: datetime | None = None,
    lines: list[tuple[str, int, Decimal, int]] | None = None,
    approver_ids: list[int] | None = None,
) -> Requisition:
    req = Requisition(
        owner_id=owner_id,
        title=title,
        vendor_name=vendor_name,
        department=department,
        needed_by=needed_by,
        status=status,
        version=version,
        archived_at=archived_at,
        received_at=received_at,
    )
    db_session.add(req)
    db_session.flush()

    if lines:
        db_session.add_all(
            [
                LineItem(
                    requisition_id=req.id,
                    description=desc,
                    ordered_qty=ordered_qty,
                    unit_price=unit_price,
                    received_qty=received_qty,
                )
                for desc, ordered_qty, unit_price, received_qty in lines
            ]
        )

    if approver_ids:
        db_session.add_all(
            [
                RequisitionApprover(requisition_id=req.id, approver_id=aid)
                for aid in approver_ids
            ]
        )

    db_session.flush()
    return req


def test_alerts_inclusion_visibility_flags_and_count_agreement(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1 = users["requester1"]
    r2 = users["requester2"]
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]

    r1_headers = login_headers(r1.email)
    r2_headers = login_headers(r2.email)
    a5k_headers = login_headers(a5k.email)
    a50k_headers = login_headers(a50k.email)

    # Unauthenticated -> 401
    assert client.get("/alerts").status_code == 401
    assert client.get("/alerts/count").status_code == 401

    # Active overdue requisition owned by r1, assigned to a5k only
    ord_overdue = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Overdue Valve",
        vendor_name="FlowCo",
        department="Maintenance",
        needed_by=date(2026, 12, 7),
        status="ordered",
        lines=[("Valve", 2, Decimal("125.00"), 0)],
        approver_ids=[a5k.id],
    )

    # Non-alert requisitions that must NOT appear
    _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Due Today",
        needed_by=date(2026, 12, 10),
        status="ordered",
        lines=[("Bolt", 2, Decimal("10.00"), 0)],
    )
    _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Due Future",
        needed_by=date(2026, 12, 15),
        status="ordered",
        lines=[("Bolt", 2, Decimal("10.00"), 0)],
    )
    _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Archived Overdue",
        needed_by=date(2026, 12, 5),
        status="ordered",
        archived_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
        lines=[("Bolt", 2, Decimal("10.00"), 0)],
    )
    _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Ordered Fully Received",
        needed_by=date(2026, 12, 5),
        status="ordered",
        lines=[("Bolt", 2, Decimal("10.00"), 2)],
    )
    for st in ("draft", "submitted", "approved", "received"):
        _seed_requisition(
            db_session,
            owner_id=r1.id,
            title=f"Skip {st}",
            needed_by=date(2026, 12, 5),
            status=st,
            received_at=datetime(2026, 12, 6, tzinfo=timezone.utc) if st == "received" else None,
            lines=[("Part", 1, Decimal("10.00"), 1 if st == "received" else 0)],
        )
    db_session.commit()

    # r2 sees zero alerts while only r1 has an overdue requisition
    r2_empty = client.get("/alerts", headers=r2_headers).json()
    assert r2_empty == {"items": [], "count": 0}
    assert client.get("/alerts/count", headers=r2_headers).json() == {"count": 0}

    # Add an overdue requisition owned by r2 (unassigned)
    r2_overdue = _seed_requisition(
        db_session,
        owner_id=r2.id,
        title="R2 Overdue",
        vendor_name="CableCo",
        department="IT",
        needed_by=date(2026, 12, 9),
        status="ordered",
        lines=[("Cable", 1, Decimal("50.00"), 0)],
    )
    db_session.commit()

    # r1 sees only own alert; assigned and dismissible are false for requesters
    r1_alerts = client.get("/alerts", headers=r1_headers)
    assert r1_alerts.status_code == 200
    r1_body = r1_alerts.json()
    assert r1_body["count"] == 1
    assert len(r1_body["items"]) == 1
    assert client.get("/alerts/count", headers=r1_headers).json() == {"count": 1}
    assert r1_body["items"][0] == {
        "requisition_id": ord_overdue.id,
        "title": "Overdue Valve",
        "vendor_name": "FlowCo",
        "department": "Maintenance",
        "owner_email": r1.email,
        "needed_by": "2026-12-07",
        "days_overdue": 3,
        "total": "250.00",
        "assigned": False,
        "dismissible": False,
    }

    # Assigned approver (a5k) sees both sorted needed_by ASC, id ASC, with assigned/dismissible on ord_overdue only
    a5k_alerts = client.get("/alerts", headers=a5k_headers).json()
    assert a5k_alerts["count"] == 2
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 2}
    assert [i["requisition_id"] for i in a5k_alerts["items"]] == [ord_overdue.id, r2_overdue.id]
    assert a5k_alerts["items"][0]["assigned"] is True
    assert a5k_alerts["items"][0]["dismissible"] is True
    assert a5k_alerts["items"][0]["days_overdue"] == 3
    assert a5k_alerts["items"][1]["assigned"] is False
    assert a5k_alerts["items"][1]["dismissible"] is False
    assert a5k_alerts["items"][1]["days_overdue"] == 1

    # Unassigned approver (a50k) sees both, neither assigned/dismissible
    a50k_alerts = client.get("/alerts", headers=a50k_headers).json()
    assert a50k_alerts["count"] == 2
    assert client.get("/alerts/count", headers=a50k_headers).json() == {"count": 2}
    assert all(i["assigned"] is False and i["dismissible"] is False for i in a50k_alerts["items"])


def test_alert_dismiss_auth_eligibility_idempotency_and_no_audit_side_effects(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1 = users["requester1"]
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]
    a_unassigned = User(
        email="approver250k@test.com",
        password_hash=TEST_PASSWORD_HASH,
        role="approver",
        approval_limit=Decimal("250000.00"),
    )
    db_session.add(a_unassigned)
    db_session.commit()
    db_session.refresh(a_unassigned)

    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)
    a50k_headers = login_headers(a50k.email)
    a_unassigned_headers = login_headers(a_unassigned.email)

    ord_both = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Assigned To Both",
        needed_by=date(2026, 12, 7),
        status="ordered",
        version=4,
        lines=[("Motor", 1, Decimal("300.00"), 0)],
        approver_ids=[a5k.id, a50k.id],
    )
    sub_assigned = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Not Ordered",
        needed_by=date(2026, 12, 5),
        status="submitted",
        lines=[("Motor", 1, Decimal("100.00"), 0)],
        approver_ids=[a5k.id],
    )
    ord_not_overdue = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Not Overdue",
        needed_by=date(2026, 12, 15),
        status="ordered",
        lines=[("Motor", 1, Decimal("100.00"), 0)],
        approver_ids=[a5k.id],
    )
    ord_archived = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Archived",
        needed_by=date(2026, 12, 5),
        status="ordered",
        archived_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
        lines=[("Motor", 1, Decimal("100.00"), 0)],
        approver_ids=[a5k.id],
    )
    r1_draft = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Hidden Draft",
        needed_by=date(2026, 12, 5),
        status="draft",
    )
    db_session.commit()

    # Error responses: 401, 403 requester, 403 unassigned, 404 not visible/missing, 409 not active alert
    assert client.post(f"/alerts/{ord_both.id}/dismiss").status_code == 401
    assert client.post(f"/alerts/{ord_both.id}/dismiss", headers=r1_headers).status_code == 403

    unassigned_resp = client.post(
        f"/alerts/{ord_both.id}/dismiss", headers=a_unassigned_headers
    )
    assert unassigned_resp.status_code == 403
    assert (
        unassigned_resp.json()["detail"]
        == "Only approvers assigned to this requisition can dismiss its alert."
    )

    assert client.post(f"/alerts/{r1_draft.id}/dismiss", headers=a5k_headers).status_code == 404
    assert client.post("/alerts/999999/dismiss", headers=a5k_headers).status_code == 404

    for ineligible_id in (sub_assigned.id, ord_not_overdue.id, ord_archived.id):
        inelig = client.post(f"/alerts/{ineligible_id}/dismiss", headers=a5k_headers)
        assert inelig.status_code == 409
        assert inelig.json()["detail"] == "This requisition is not an active alert."

    # First dismiss succeeds and hides only for a5k
    d1 = client.post(f"/alerts/{ord_both.id}/dismiss", headers=a5k_headers)
    assert d1.status_code == 200
    assert d1.json() == {"requisition_id": ord_both.id, "dismissed": True}

    assert client.get("/alerts", headers=a5k_headers).json() == {"items": [], "count": 0}
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 0}

    # Still active for other assigned approver, unassigned approver, and requester
    assert client.get("/alerts/count", headers=a50k_headers).json() == {"count": 1}
    assert client.get("/alerts/count", headers=a_unassigned_headers).json() == {"count": 1}
    assert client.get("/alerts/count", headers=r1_headers).json() == {"count": 1}

    # Idempotent repeat dismiss returns 200 (never 409) and keeps 1 dismissal row
    d2 = client.post(f"/alerts/{ord_both.id}/dismiss", headers=a5k_headers)
    assert d2.status_code == 200
    assert d2.json() == {"requisition_id": ord_both.id, "dismissed": True}

    db_session.expire_all()
    dismissals = db_session.scalars(
        select(AlertDismissal).where(
            AlertDismissal.requisition_id == ord_both.id,
            AlertDismissal.approver_id == a5k.id,
        )
    ).all()
    assert len(dismissals) == 1
    assert dismissals[0].needed_by_snapshot == date(2026, 12, 7)

    # Requisition status, version, and events untouched
    req_obj = db_session.get(Requisition, ord_both.id)
    assert req_obj.status == "ordered"
    assert req_obj.version == 4
    events = db_session.scalars(
        select(RequisitionEvent).where(RequisitionEvent.requisition_id == ord_both.id)
    ).all()
    assert events == []


def test_alert_reappearance_on_extend_and_disappearance_on_full_receipt(
    client, db_session, users, login_headers, monkeypatch
):
    current = {"today": date(2026, 12, 10)}
    monkeypatch.setattr(overdue_service, "current_date", lambda: current["today"])

    r1 = users["requester1"]
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)

    req = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Extendable Overdue",
        needed_by=date(2026, 12, 5),
        status="ordered",
        version=4,
        lines=[("Pump", 4, Decimal("25.00"), 1)],
        approver_ids=[a5k.id],
    )
    db_session.flush()
    line_id = db_session.scalar(
        select(LineItem.id).where(LineItem.requisition_id == req.id)
    )
    db_session.commit()

    # Dismiss for 2026-12-05 -> hidden
    assert client.post(f"/alerts/{req.id}/dismiss", headers=a5k_headers).status_code == 200
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 0}

    # Extend to future date 2026-12-15 -> not overdue yet -> hidden
    ext1 = client.patch(
        f"/requisitions/{req.id}/needed-by",
        headers=a5k_headers,
        json={"needed_by": "2026-12-15"},
    )
    assert ext1.status_code == 200
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 0}

    # Advance today past 2026-12-15 -> reappears for a5k
    current["today"] = date(2026, 12, 16)
    reappeared = client.get("/alerts", headers=a5k_headers).json()
    assert reappeared["count"] == 1
    assert reappeared["items"][0]["needed_by"] == "2026-12-15"
    assert reappeared["items"][0]["days_overdue"] == 1

    # Dismiss for 2026-12-15 -> hidden
    assert client.post(f"/alerts/{req.id}/dismiss", headers=a5k_headers).status_code == 200
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 0}

    # Advance today, then extend to a later date that is STILL in the past -> reappears immediately
    current["today"] = date(2026, 12, 25)
    ext2 = client.patch(
        f"/requisitions/{req.id}/needed-by",
        headers=a5k_headers,
        json={"needed_by": "2026-12-20"},
    )
    assert ext2.status_code == 200
    immediate = client.get("/alerts", headers=a5k_headers).json()
    assert immediate["count"] == 1
    assert immediate["items"][0]["needed_by"] == "2026-12-20"
    assert immediate["items"][0]["days_overdue"] == 5

    # Dismiss again -> hides alert and updates snapshot in place
    assert client.post(f"/alerts/{req.id}/dismiss", headers=a5k_headers).status_code == 200
    assert client.get("/alerts/count", headers=a5k_headers).json() == {"count": 0}
    db_session.expire_all()
    dismissal = db_session.scalar(
        select(AlertDismissal).where(
            AlertDismissal.requisition_id == req.id,
            AlertDismissal.approver_id == a5k.id,
        )
    )
    assert dismissal.needed_by_snapshot == date(2026, 12, 20)

    # Receive remaining 3 items -> transitions to received -> no alert even past due date
    rec = client.post(
        f"/requisitions/{req.id}/lines/{line_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 3},
    )
    assert rec.status_code == 200
    assert rec.json()["status"] == "received"

    a50k_headers = login_headers(users["approver_50k"].email)
    r1_headers = login_headers(r1.email)
    assert client.get("/alerts", headers=a5k_headers).json() == {"items": [], "count": 0}
    assert client.get("/alerts", headers=a50k_headers).json() == {"items": [], "count": 0}
    assert client.get("/alerts", headers=r1_headers).json() == {"items": [], "count": 0}


def test_alerts_list_query_count_bounded_between_1_and_10(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1_id = users["requester1"].id
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)
    engine = db_session.get_bind()

    def _count_list_queries() -> int:
        stmts: list[str] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            if "requisitions" in statement.lower():
                stmts.append(statement)

        event.listen(engine, "before_cursor_execute", _before)
        try:
            resp = client.get("/alerts", headers=a5k_headers)
            assert resp.status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", _before)
        return len(stmts)

    _seed_requisition(
        db_session,
        owner_id=r1_id,
        title="Alert 0",
        needed_by=date(2026, 12, 1),
        status="ordered",
        lines=[("Part", 2, Decimal("15.00"), 0)],
        approver_ids=[a5k.id],
    )
    db_session.commit()

    count_1 = _count_list_queries()
    assert count_1 == 1

    for i in range(1, 10):
        _seed_requisition(
            db_session,
            owner_id=r1_id,
            title=f"Alert {i}",
            needed_by=date(2026, 12, 1 + (i % 5)),
            status="ordered",
            lines=[("Part", i + 1, Decimal("15.00"), 0)],
            approver_ids=[a5k.id] if i % 2 == 0 else None,
        )
    db_session.commit()

    count_10 = _count_list_queries()
    assert count_10 == count_1 == 1
