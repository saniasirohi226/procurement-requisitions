from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import LineItem, Requisition, RequisitionEvent
from app.services import lifecycle as lifecycle_service


def _create_draft_with_lines(
    client,
    headers,
    lines=None,
    *,
    title="CNC Mill Parts",
    vendor_name="Acme Industrial",
    department="Manufacturing",
    needed_by="2026-12-20",
):
    req = client.post(
        "/requisitions",
        headers=headers,
        json={
            "title": title,
            "vendor_name": vendor_name,
            "department": department,
            "needed_by": needed_by,
        },
    )
    assert req.status_code == 201, req.text
    req_id = req.json()["id"]

    line_ids = []
    for line in lines or []:
        resp = client.post(
            f"/requisitions/{req_id}/lines",
            headers=headers,
            json=line,
        )
        assert resp.status_code == 201, resp.text
        line_ids.append(resp.json()["id"])
    return req_id, line_ids


def test_submit_rules_roles_visibility_and_events(client, db_session, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    r2_headers = login_headers(users["requester2"].email)
    approver_headers = login_headers(users["approver_5k"].email)

    empty_id, _ = _create_draft_with_lines(client, r1_headers, lines=[])

    # Wrong role -> 403; another requester -> 404
    assert client.post(f"/requisitions/{empty_id}/submit", headers=approver_headers).status_code == 403
    assert client.post(f"/requisitions/{empty_id}/submit", headers=r2_headers).status_code == 404

    # Empty requisition -> 409
    empty_submit = client.post(f"/requisitions/{empty_id}/submit", headers=r1_headers)
    assert empty_submit.status_code == 409
    assert empty_submit.json()["detail"] == "Add at least one line item before submitting."

    # Archived draft cannot be submitted -> 409
    req_obj = db_session.get(Requisition, empty_id)
    db_session.add(
        LineItem(
            requisition_id=empty_id,
            description="Clamp",
            ordered_qty=1,
            unit_price=Decimal("25.00"),
        )
    )
    req_obj.archived_at = req_obj.created_at
    db_session.commit()

    arch_submit = client.post(f"/requisitions/{empty_id}/submit", headers=r1_headers)
    assert arch_submit.status_code == 409
    assert arch_submit.json()["detail"] == "This requisition is archived. Restore it before doing anything else."

    # Happy path submit
    req_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Endmill", "ordered_qty": 2, "unit_price": "50.00"}],
    )
    resp = client.post(f"/requisitions/{req_id}/submit", headers=r1_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "submitted"
    assert body["version"] == 2
    assert body["total"] == "100.00"

    # Submitting again -> 409
    again = client.post(f"/requisitions/{req_id}/submit", headers=r1_headers)
    assert again.status_code == 409
    assert "Submitted" in again.json()["detail"]

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == req_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    last_event = events[-1]
    assert last_event.event_type == "status_change"
    assert last_event.entity_type == "requisition"
    assert last_event.old_status == "draft"
    assert last_event.new_status == "submitted"
    assert last_event.actor_id == users["requester1"].id


def test_approve_limits_equal_boundary_and_higher_approver_message(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)
    a50k_headers = login_headers(users["approver_50k"].email)

    # Draft is invisible to approver -> 404 (not 409), requester -> 403
    draft_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Exact Limit", "ordered_qty": 1, "unit_price": "5000.00"}],
    )
    assert client.post(f"/requisitions/{draft_id}/approve", headers=r1_headers).status_code == 403
    assert client.post(f"/requisitions/{draft_id}/approve", headers=a5k_headers).status_code == 404

    # Total == limit (5000.00 == 5000.00) is allowed
    assert client.post(f"/requisitions/{draft_id}/submit", headers=r1_headers).status_code == 200
    eq_resp = client.post(f"/requisitions/{draft_id}/approve", headers=a5k_headers)
    assert eq_resp.status_code == 200
    assert eq_resp.json()["status"] == "approved"
    assert eq_resp.json()["version"] == 3

    # Total > 5000.00 -> 403 naming higher approvers, stays submitted
    big_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Lathe", "ordered_qty": 1, "unit_price": "12400.00"}],
    )
    assert client.post(f"/requisitions/{big_id}/submit", headers=r1_headers).status_code == 200
    over_5k = client.post(f"/requisitions/{big_id}/approve", headers=a5k_headers)
    assert over_5k.status_code == 403
    assert "12400.00" in over_5k.json()["detail"]
    assert "5000.00" in over_5k.json()["detail"]
    assert "approver50k@test.com (50000.00)" in over_5k.json()["detail"]
    assert client.get(f"/requisitions/{big_id}", headers=a50k_headers).json()["status"] == "submitted"

    # Higher approver succeeds
    ok_50k = client.post(f"/requisitions/{big_id}/approve", headers=a50k_headers)
    assert ok_50k.status_code == 200
    assert ok_50k.json()["status"] == "approved"

    # Total above all approvers -> "No approver currently has a high enough limit."
    huge_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "CNC Cell", "ordered_qty": 1, "unit_price": "999999.00"}],
    )
    assert client.post(f"/requisitions/{huge_id}/submit", headers=r1_headers).status_code == 200
    over_all = client.post(f"/requisitions/{huge_id}/approve", headers=a50k_headers)
    assert over_all.status_code == 403
    assert "No approver currently has a high enough limit." in over_all.json()["detail"]


def test_reject_ignores_limit_trims_reason_and_returns_detail(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    req_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Robot Arm", "ordered_qty": 1, "unit_price": "40000.00"}],
    )
    assert client.post(f"/requisitions/{req_id}/submit", headers=r1_headers).status_code == 200

    # Blank / missing reason -> 422
    assert (
        client.post(f"/requisitions/{req_id}/reject", headers=a5k_headers, json={"reason": "   "}).status_code
        == 422
    )
    assert (
        client.post(f"/requisitions/{req_id}/reject", headers=a5k_headers, json={}).status_code
        == 422
    )

    # Low-limit approver CAN reject high-total requisition and receives 200 detail directly
    rej = client.post(
        f"/requisitions/{req_id}/reject",
        headers=a5k_headers,
        json={"reason": "  Need three vendor quotes  "},
    )
    assert rej.status_code == 200
    body = rej.json()
    assert body["status"] == "draft"
    assert body["version"] == 3

    # Now Draft again, approver can no longer GET it -> 404
    assert client.get(f"/requisitions/{req_id}", headers=a5k_headers).status_code == 404

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == req_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    rej_evt = events[-1]
    assert rej_evt.event_type == "rejection"
    assert rej_evt.entity_type == "requisition"
    assert rej_evt.old_status == "submitted"
    assert rej_evt.new_status == "draft"
    assert rej_evt.reason == "Need three vendor quotes"


def test_order_rules_and_concurrent_approvals(client, db_session, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)
    a50k_headers = login_headers(users["approver_50k"].email)

    req_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Gauges", "ordered_qty": 2, "unit_price": "100.00"}],
    )
    assert client.post(f"/requisitions/{req_id}/order", headers=r1_headers).status_code == 403
    assert client.post(f"/requisitions/{req_id}/order", headers=a5k_headers).status_code == 404

    assert client.post(f"/requisitions/{req_id}/submit", headers=r1_headers).status_code == 200
    assert client.post(f"/requisitions/{req_id}/order", headers=a5k_headers).status_code == 409

    def _approve(hdrs):
        return client.post(f"/requisitions/{req_id}/approve", headers=hdrs).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(list(pool.map(_approve, [a5k_headers, a50k_headers])))

    assert statuses == [200, 409]
    order_resp = client.post(f"/requisitions/{req_id}/order", headers=a5k_headers)
    assert order_resp.status_code == 200
    assert order_resp.json()["status"] == "ordered"
    assert order_resp.json()["version"] == 4


def test_lifecycle_submit_rolls_back_when_record_event_fails(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)
    draft_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Motor", "ordered_qty": 2, "unit_price": "100.00"}],
    )

    monkeypatch.setattr(
        lifecycle_service,
        "record_event",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Simulated audit failure")),
    )

    with TestClient(app, raise_server_exceptions=False) as unsafe:
        assert unsafe.post(f"/requisitions/{draft_id}/submit", headers=r1_headers).status_code == 500

    db_session.expire_all()
    draft_obj = db_session.get(Requisition, draft_id)
    assert draft_obj.status == "draft"
    assert draft_obj.version == 1
