from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.main import app
from app.models import Requisition, RequisitionApprover, RequisitionEvent
from app.services import assignments as assignment_service
from tests.conftest import TEST_ENGINE


def _make_req(client, headers, *, title="Pump Spare", status_value="submitted", price="100.00", db_session=None):
    resp = client.post(
        "/requisitions",
        headers=headers,
        json={
            "title": title,
            "vendor_name": "Acme Flow",
            "department": "Maintenance",
            "needed_by": "2026-12-28",
        },
    )
    assert resp.status_code == 201, resp.text
    req_id = resp.json()["id"]
    line = client.post(
        f"/requisitions/{req_id}/lines",
        headers=headers,
        json={"description": "Seal kit", "ordered_qty": 1, "unit_price": price},
    )
    assert line.status_code == 201, line.text
    line_id = line.json()["id"]

    if status_value != "draft":
        if status_value == "submitted":
            assert client.post(f"/requisitions/{req_id}/submit", headers=headers).status_code == 200
        else:
            req_obj = db_session.get(Requisition, req_id)
            req_obj.status = status_value
            db_session.commit()
    return req_id, line_id


# ---------------------------------------------------------------------------
# 1. Assignment CRUD, Validation, Idempotency & Audit Events
# ---------------------------------------------------------------------------

def test_assign_and_remove_approver_rules_idempotency_and_events(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]
    a5k_headers = login_headers(a5k.email)

    draft_id, _ = _make_req(client, r1_headers, status_value="draft")
    sub_id, _ = _make_req(client, r1_headers, status_value="submitted")
    ord_id, _ = _make_req(client, r1_headers, status_value="ordered", db_session=db_session)

    # Requesters cannot assign or remove -> 403
    assert (
        client.put(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=r1_headers).status_code
        == 403
    )
    assert (
        client.delete(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=r1_headers).status_code
        == 403
    )

    # Others' draft is invisible to approver -> 404
    assert (
        client.put(f"/requisitions/{draft_id}/approvers/{a5k.id}", headers=a5k_headers).status_code
        == 404
    )

    # Missing target user -> 404; non-approver target user -> 422
    assert (
        client.put(f"/requisitions/{sub_id}/approvers/999999", headers=a5k_headers).status_code
        == 404
    )
    non_approver = client.put(
        f"/requisitions/{sub_id}/approvers/{users['requester2'].id}",
        headers=a5k_headers,
    )
    assert non_approver.status_code == 422

    # Assign two approvers on submitted requisition
    put1 = client.put(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=a5k_headers)
    assert put1.status_code == 200
    assert put1.json()["assigned_approvers"] == [{"id": a5k.id, "email": a5k.email}]

    # Duplicate assign is idempotent -> 200, no duplicate row, no extra audit event
    events_before = db_session.scalars(
        select(RequisitionEvent).where(RequisitionEvent.requisition_id == sub_id)
    ).all()
    dup_put = client.put(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=a5k_headers)
    assert dup_put.status_code == 200
    events_after_dup = db_session.scalars(
        select(RequisitionEvent).where(RequisitionEvent.requisition_id == sub_id)
    ).all()
    assert len(events_after_dup) == len(events_before)

    put2 = client.put(f"/requisitions/{sub_id}/approvers/{a50k.id}", headers=a5k_headers)
    assert put2.status_code == 200
    assert put2.json()["assigned_approvers"] == [
        {"id": a5k.id, "email": a5k.email},
        {"id": a50k.id, "email": a50k.email},
    ]

    # Remove first approver, then remove non-existent assignment (idempotent no-op)
    rem1 = client.delete(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=a5k_headers)
    assert rem1.status_code == 200
    assert rem1.json()["assigned_approvers"] == [{"id": a50k.id, "email": a50k.email}]

    ev_count_pre_noop = len(
        db_session.scalars(
            select(RequisitionEvent).where(RequisitionEvent.requisition_id == sub_id)
        ).all()
    )
    rem_noop = client.delete(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=a5k_headers)
    assert rem_noop.status_code == 200
    ev_count_post_noop = len(
        db_session.scalars(
            select(RequisitionEvent).where(RequisitionEvent.requisition_id == sub_id)
        ).all()
    )
    assert ev_count_post_noop == ev_count_pre_noop

    # Check before/after ID lists in updated audit events
    events = db_session.scalars(
        select(RequisitionEvent)
        .where(
            RequisitionEvent.requisition_id == sub_id,
            RequisitionEvent.event_type == "updated",
        )
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    assert len(events) == 3
    assert events[0].changes["action"] == "assigned"
    assert events[0].changes["assigned_approver_ids"] == {"old": [], "new": [a5k.id]}
    assert events[1].changes["assigned_approver_ids"] == {
        "old": [a5k.id],
        "new": sorted([a5k.id, a50k.id]),
    }
    assert events[2].changes["action"] == "removed"
    assert events[2].changes["approver_id"] == a5k.id
    assert events[2].changes["assigned_approver_ids"] == {
        "old": sorted([a5k.id, a50k.id]),
        "new": [a50k.id],
    }

    # Works on ordered requisitions too, and blocks archived requisitions (409)
    assert (
        client.put(f"/requisitions/{ord_id}/approvers/{a5k.id}", headers=a5k_headers).status_code
        == 200
    )
    assert client.post(f"/requisitions/{ord_id}/archive", headers=a5k_headers).status_code == 200
    arch_put = client.put(f"/requisitions/{ord_id}/approvers/{a50k.id}", headers=a5k_headers)
    assert arch_put.status_code == 409
    assert arch_put.json()["detail"] == "This requisition is archived. Restore it before doing anything else."
    arch_del = client.delete(f"/requisitions/{ord_id}/approvers/{a5k.id}", headers=a5k_headers)
    assert arch_del.status_code == 409
    assert arch_del.json()["detail"] == "This requisition is archived. Restore it before doing anything else."


def test_concurrent_assign_and_atomicity_rollback(client, db_session, users, login_headers, monkeypatch):
    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]
    a5k_headers = login_headers(a5k.email)

    sub_id, _ = _make_req(client, r1_headers, status_value="submitted")

    def _put(_):
        return client.put(f"/requisitions/{sub_id}/approvers/{a50k.id}", headers=a5k_headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_put, [1, 2]))

    assert results == [200, 200]
    rows = db_session.scalars(
        select(RequisitionApprover).where(RequisitionApprover.requisition_id == sub_id)
    ).all()
    upd_events = db_session.scalars(
        select(RequisitionEvent).where(
            RequisitionEvent.requisition_id == sub_id,
            RequisitionEvent.event_type == "updated",
        )
    ).all()
    assert len(rows) == 1
    assert len(upd_events) == 1

    # Roll back assign and remove when record_event raises
    monkeypatch.setattr(
        assignment_service,
        "record_event",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("audit fail")),
    )
    with TestClient(app, raise_server_exceptions=False) as unsafe:
        assert (
            unsafe.put(f"/requisitions/{sub_id}/approvers/{a5k.id}", headers=a5k_headers).status_code
            == 500
        )
        assert (
            unsafe.delete(f"/requisitions/{sub_id}/approvers/{a50k.id}", headers=a5k_headers).status_code
            == 500
        )

    db_session.expire_all()
    final_rows = db_session.scalars(
        select(RequisitionApprover).where(RequisitionApprover.requisition_id == sub_id)
    ).all()
    assert [r.approver_id for r in final_rows] == [a50k.id]


# ---------------------------------------------------------------------------
# 2. Assignment Eligibility Integration with Lifecycle
# ---------------------------------------------------------------------------

def test_assigned_approvers_restrict_decide_not_order_or_receive(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]
    a5k_headers = login_headers(a5k.email)
    a50k_headers = login_headers(a50k.email)

    sub_id, line_id = _make_req(client, r1_headers, status_value="submitted", price="200.00")

    # Assign only approver_50k
    assert (
        client.put(f"/requisitions/{sub_id}/approvers/{a50k.id}", headers=a5k_headers).status_code
        == 200
    )

    # Unassigned approver_5k gets 403 on approve and reject
    deny_app = client.post(f"/requisitions/{sub_id}/approve", headers=a5k_headers)
    assert deny_app.status_code == 403
    assert "not eligible" in deny_app.json()["detail"]

    deny_rej = client.post(
        f"/requisitions/{sub_id}/reject",
        headers=a5k_headers,
        json={"reason": "Not assigned"},
    )
    assert deny_rej.status_code == 403
    assert "not eligible" in deny_rej.json()["detail"]

    # Assigned approver_50k approves -> approved; ANY approver can still order and receive
    assert client.post(f"/requisitions/{sub_id}/approve", headers=a50k_headers).status_code == 200
    assert client.post(f"/requisitions/{sub_id}/order", headers=a5k_headers).status_code == 200
    recv = client.post(
        f"/requisitions/{sub_id}/lines/{line_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 1},
    )
    assert recv.status_code == 200
    assert recv.json()["status"] == "received"

    # Removing all assignments opens decide back up to any approver
    sub2_id, _ = _make_req(client, r1_headers, status_value="submitted", price="200.00")
    assert client.put(f"/requisitions/{sub2_id}/approvers/{a50k.id}", headers=a50k_headers).status_code == 200
    assert client.delete(f"/requisitions/{sub2_id}/approvers/{a50k.id}", headers=a50k_headers).status_code == 200
    assert client.post(f"/requisitions/{sub2_id}/approve", headers=a5k_headers).status_code == 200


# ---------------------------------------------------------------------------
# 3. Users Endpoint & Approver Queue Filters
# ---------------------------------------------------------------------------

def test_users_endpoint_auth_and_filtering(client, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    assert client.get("/users").status_code == 401
    assert client.get("/users", headers=r1_headers).status_code == 403
    assert client.get("/users?role=admin", headers=a5k_headers).status_code == 422

    all_resp = client.get("/users", headers=a5k_headers)
    assert all_resp.status_code == 200
    all_users = all_resp.json()
    assert len(all_users) == 4
    for u in all_users:
        assert set(u.keys()) == {"id", "email", "role", "approval_limit"}
        assert "password_hash" not in u

    app_resp = client.get("/users?role=approver", headers=a5k_headers)
    assert app_resp.status_code == 200
    app_users = app_resp.json()
    assert len(app_users) == 2
    assert all(u["role"] == "approver" for u in app_users)


def test_list_status_and_assigned_to_me_queue_filters_and_no_n_plus_one(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]
    a5k_headers = login_headers(a5k.email)

    draft_id, _ = _make_req(client, r1_headers, title="Hidden Draft", status_value="draft")
    sub_mine_both, _ = _make_req(client, r1_headers, title="Sub Both", status_value="submitted")
    sub_other, _ = _make_req(client, r1_headers, title="Sub Other", status_value="submitted")
    sub_unassigned, _ = _make_req(client, r1_headers, title="Sub Unassigned", status_value="submitted")
    ord_mine, _ = _make_req(client, r1_headers, title="Ord Mine", status_value="ordered", db_session=db_session)

    client.put(f"/requisitions/{sub_mine_both}/approvers/{a5k.id}", headers=a5k_headers)
    client.put(f"/requisitions/{sub_mine_both}/approvers/{a50k.id}", headers=a5k_headers)
    client.put(f"/requisitions/{sub_other}/approvers/{a50k.id}", headers=a5k_headers)
    client.put(f"/requisitions/{ord_mine}/approvers/{a5k.id}", headers=a5k_headers)

    # Requester cannot use assigned_to_me -> 403
    assert client.get("/requisitions?assigned_to_me=true", headers=r1_headers).status_code == 403

    # Conflicting or invalid status -> 422
    assert client.get("/requisitions?status=ordered&assigned_to_me=true", headers=a5k_headers).status_code == 422
    assert client.get("/requisitions?status=invalid", headers=a5k_headers).status_code == 422

    # Approver filtering by status=draft still sees 0 others' drafts
    assert client.get("/requisitions?status=draft", headers=a5k_headers).json()["total"] == 0

    # Multi-approver requisition appears once in list and queue
    sub_list = client.get("/requisitions?status=submitted", headers=a5k_headers).json()
    sub_ids = [item["id"] for item in sub_list["items"]]
    assert sub_list["total"] == 3
    assert sub_ids.count(sub_mine_both) == 1
    assert draft_id not in sub_ids

    queue = client.get("/requisitions?status=submitted&assigned_to_me=true", headers=a5k_headers).json()
    assert queue["total"] == 1
    assert [item["id"] for item in queue["items"]] == [sub_mine_both]

    # Statement count stays constant when scaling assigned requisitions from 1 to 10
    def _count_queue_queries():
        count = 0

        def _before(conn, cursor, statement, parameters, context, executemany):
            nonlocal count
            count += 1

        event.listen(TEST_ENGINE, "before_cursor_execute", _before)
        try:
            resp = client.get(
                "/requisitions?status=submitted&assigned_to_me=true&page=1&page_size=20",
                headers=a5k_headers,
            )
            assert resp.status_code == 200
        finally:
            event.remove(TEST_ENGINE, "before_cursor_execute", _before)
        return count

    q1 = _count_queue_queries()
    r1_id = users["requester1"].id
    extra_reqs = [
        Requisition(
            owner_id=r1_id,
            title=f"Queue {i}",
            vendor_name="Acme Flow",
            department="Maintenance",
            needed_by=date(2026, 12, 28),
            status="submitted",
        )
        for i in range(9)
    ]
    db_session.add_all(extra_reqs)
    db_session.flush()
    db_session.add_all(
        [
            RequisitionApprover(requisition_id=req_obj.id, approver_id=a5k.id)
            for req_obj in extra_reqs
        ]
    )
    db_session.commit()
    q10 = _count_queue_queries()
    assert q10 == q1
