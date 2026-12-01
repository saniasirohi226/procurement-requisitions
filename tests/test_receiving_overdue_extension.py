from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import LineItem, Receipt, Requisition, RequisitionEvent
from app.services import lifecycle as lifecycle_service
from app.services import overdue as overdue_service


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


def _move_to_ordered(client, r_headers, approver_headers, lines=None, needed_by="2026-12-20"):
    req_id, line_ids = _create_draft_with_lines(
        client,
        r_headers,
        lines=lines or [{"description": "Bearing", "ordered_qty": 4, "unit_price": "100.00"}],
        needed_by=needed_by,
    )
    assert client.post(f"/requisitions/{req_id}/submit", headers=r_headers).status_code == 200
    assert client.post(f"/requisitions/{req_id}/approve", headers=approver_headers).status_code == 200
    order_resp = client.post(f"/requisitions/{req_id}/order", headers=approver_headers)
    assert order_resp.status_code == 200
    return req_id, line_ids


def test_receiving_partial_then_complete_and_validation(client, db_session, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)
    a50k_headers = login_headers(users["approver_50k"].email)

    req_id, line_ids = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[
            {"description": "Bolts", "ordered_qty": 5, "unit_price": "10.00"},
            {"description": "Nuts", "ordered_qty": 3, "unit_price": "5.00"},
        ],
    )
    line1_id, line2_id = line_ids

    assert client.post(f"/requisitions/{req_id}/submit", headers=r1_headers).status_code == 200
    pre_recv = client.post(
        f"/requisitions/{req_id}/lines/{line1_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 1},
    )
    assert pre_recv.status_code == 409
    assert "Submitted" in pre_recv.json()["detail"]

    assert client.post(f"/requisitions/{req_id}/approve", headers=a5k_headers).status_code == 200
    assert client.post(f"/requisitions/{req_id}/order", headers=a5k_headers).status_code == 200

    # Role, boolean/invalid quantity, and missing line checks
    assert (
        client.post(
            f"/requisitions/{req_id}/lines/{line1_id}/receipts",
            headers=r1_headers,
            json={"quantity": 1},
        ).status_code
        == 403
    )
    for bad_json in ({"quantity": True}, {"quantity": 0}, {"quantity": -1}):
        assert (
            client.post(
                f"/requisitions/{req_id}/lines/{line1_id}/receipts",
                headers=a5k_headers,
                json=bad_json,
            ).status_code
            == 422
        )
    assert (
        client.post(
            f"/requisitions/{req_id}/lines/999999/receipts",
            headers=a5k_headers,
            json={"quantity": 1},
        ).status_code
        == 404
    )

    # Partial receipt on line 1 (3 of 5) -> stays ordered, version stays 4, received_at None
    p1 = client.post(
        f"/requisitions/{req_id}/lines/{line1_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 3},
    )
    assert p1.status_code == 200
    p1_body = p1.json()
    assert p1_body["status"] == "ordered"
    assert p1_body["version"] == 4
    assert p1_body["received_at"] is None
    assert [li["received_qty"] for li in p1_body["line_items"]] == [3, 0]

    # Over-receiving remaining (3 > 2 remaining) -> 409
    too_much = client.post(
        f"/requisitions/{req_id}/lines/{line1_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 3},
    )
    assert too_much.status_code == 409
    assert too_much.json()["detail"] == "Cannot receive 3; only 2 remaining on this line."

    # Complete line 1 (remaining 2), still ordered because line 2 has 0/3
    p2 = client.post(
        f"/requisitions/{req_id}/lines/{line1_id}/receipts",
        headers=a5k_headers,
        json={"quantity": 2},
    )
    assert p2.status_code == 200
    assert p2.json()["status"] == "ordered"
    assert p2.json()["version"] == 4
    assert p2.json()["received_at"] is None

    # Complete line 2 (3 of 3) by a different approver -> transitions ordered -> received
    final = client.post(
        f"/requisitions/{req_id}/lines/{line2_id}/receipts",
        headers=a50k_headers,
        json={"quantity": 3},
    )
    assert final.status_code == 200
    f_body = final.json()
    assert f_body["status"] == "received"
    assert f_body["version"] == 5
    assert f_body["received_at"] is not None
    assert [li["received_qty"] for li in f_body["line_items"]] == [5, 3]

    # Receiving on already-received requisition -> 409
    after_recv = client.post(
        f"/requisitions/{req_id}/lines/{line2_id}/receipts",
        headers=a50k_headers,
        json={"quantity": 1},
    )
    assert after_recv.status_code == 409
    assert "Received" in after_recv.json()["detail"]

    receipts = db_session.scalars(select(Receipt).order_by(Receipt.id.asc())).all()
    assert [(r.line_item_id, r.quantity, r.recorded_by) for r in receipts] == [
        (line1_id, 3, users["approver_5k"].id),
        (line1_id, 2, users["approver_5k"].id),
        (line2_id, 3, users["approver_50k"].id),
    ]

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == req_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    assert events[-2].event_type == "receipt"
    assert events[-2].entity_type == "line_item"
    assert events[-2].changes == {
        "line_item_id": line2_id,
        "quantity": 3,
        "received_qty": {"old": 0, "new": 3},
    }
    assert events[-1].event_type == "status_change"
    assert events[-1].entity_type == "requisition"
    assert events[-1].old_status == "ordered"
    assert events[-1].new_status == "received"
    assert events[-1].actor_id == users["approver_50k"].id


def test_derived_overdue_list_and_detail_with_patched_today(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    overdue_id, _ = _move_to_ordered(client, r1_headers, a5k_headers, needed_by="2026-12-09")
    due_today_id, _ = _move_to_ordered(client, r1_headers, a5k_headers, needed_by="2026-12-10")
    approved_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Part", "ordered_qty": 2, "unit_price": "10.00"}],
        needed_by="2026-12-05",
    )
    client.post(f"/requisitions/{approved_id}/submit", headers=r1_headers)
    client.post(f"/requisitions/{approved_id}/approve", headers=a5k_headers)

    rec_id, rec_lines = _move_to_ordered(client, r1_headers, a5k_headers, needed_by="2026-12-01")
    client.post(
        f"/requisitions/{rec_id}/lines/{rec_lines[0]}/receipts",
        headers=a5k_headers,
        json={"quantity": 4},
    )

    assert client.get(f"/requisitions/{overdue_id}", headers=a5k_headers).json()["is_overdue"] is True
    assert client.get(f"/requisitions/{due_today_id}", headers=a5k_headers).json()["is_overdue"] is False
    assert client.get(f"/requisitions/{approved_id}", headers=a5k_headers).json()["is_overdue"] is False
    assert client.get(f"/requisitions/{rec_id}", headers=a5k_headers).json()["is_overdue"] is False

    list_resp = client.get("/requisitions", headers=a5k_headers)
    assert list_resp.status_code == 200
    by_id = {item["id"]: item["is_overdue"] for item in list_resp.json()["items"]}
    assert by_id == {
        overdue_id: True,
        due_today_id: False,
        approved_id: False,
        rec_id: False,
    }


def test_needed_by_extension_rules_and_draft_patch_preserved(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    monkeypatch.setattr(overdue_service, "current_date", lambda: date(2026, 12, 20))

    draft_id, _ = _create_draft_with_lines(
        client,
        r1_headers,
        lines=[{"description": "Sensor", "ordered_qty": 1, "unit_price": "100.00"}],
        needed_by="2026-12-01",
    )

    assert (
        client.patch(
            f"/requisitions/{draft_id}/needed-by",
            headers=r1_headers,
            json={"needed_by": "2026-12-30"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/requisitions/{draft_id}/needed-by",
            headers=a5k_headers,
            json={"needed_by": "2026-12-30"},
        ).status_code
        == 404
    )

    client.post(f"/requisitions/{draft_id}/submit", headers=r1_headers)
    not_ordered = client.patch(
        f"/requisitions/{draft_id}/needed-by",
        headers=a5k_headers,
        json={"needed_by": "2026-12-30"},
    )
    assert not_ordered.status_code == 409
    assert not_ordered.json()["detail"] == "The needed-by date can only be extended while the requisition is Ordered."

    client.post(f"/requisitions/{draft_id}/approve", headers=a5k_headers)
    client.post(f"/requisitions/{draft_id}/order", headers=a5k_headers)

    assert (
        client.patch(
            f"/requisitions/{draft_id}",
            headers=r1_headers,
            json={"needed_by": "2026-12-30"},
        ).status_code
        == 409
    )

    for bad_date in ("2026-12-01", "2026-11-20"):
        bad = client.patch(
            f"/requisitions/{draft_id}/needed-by",
            headers=a5k_headers,
            json={"needed_by": bad_date},
        )
        assert bad.status_code == 422
        assert "2026-12-01" in bad.json()["detail"]

    # Strictly later date even still in the past (2026-12-10 < today 2026-12-20) is allowed
    past_later = client.patch(
        f"/requisitions/{draft_id}/needed-by",
        headers=a5k_headers,
        json={"needed_by": "2026-12-10"},
    )
    assert past_later.status_code == 200
    assert past_later.json()["needed_by"] == "2026-12-10"
    assert past_later.json()["version"] == 4
    assert past_later.json()["is_overdue"] is True

    future_later = client.patch(
        f"/requisitions/{draft_id}/needed-by",
        headers=a5k_headers,
        json={"needed_by": "2026-12-25"},
    )
    assert future_later.status_code == 200
    assert future_later.json()["needed_by"] == "2026-12-25"
    assert future_later.json()["is_overdue"] is False

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == draft_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    assert events[-2].event_type == "needed_by_extended"
    assert events[-2].entity_type == "requisition"
    assert events[-2].changes == {"needed_by": {"old": "2026-12-01", "new": "2026-12-10"}}
    assert events[-1].changes == {"needed_by": {"old": "2026-12-10", "new": "2026-12-25"}}


def test_receiving_and_needed_by_roll_back_when_record_event_fails(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    ord_id, ord_lines = _move_to_ordered(
        client,
        r1_headers,
        a5k_headers,
        lines=[{"description": "Valve", "ordered_qty": 2, "unit_price": "100.00"}],
        needed_by="2026-12-15",
    )

    monkeypatch.setattr(
        lifecycle_service,
        "record_event",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Simulated audit failure")),
    )

    with TestClient(app, raise_server_exceptions=False) as unsafe:
        assert (
            unsafe.post(
                f"/requisitions/{ord_id}/lines/{ord_lines[0]}/receipts",
                headers=a5k_headers,
                json={"quantity": 2},
            ).status_code
            == 500
        )
        assert (
            unsafe.patch(
                f"/requisitions/{ord_id}/needed-by",
                headers=a5k_headers,
                json={"needed_by": "2026-12-30"},
            ).status_code
            == 500
        )

    db_session.expire_all()
    ord_obj = db_session.get(Requisition, ord_id)
    assert ord_obj.status == "ordered"
    assert ord_obj.version == 4
    assert ord_obj.received_at is None
    assert ord_obj.needed_by == date(2026, 12, 15)
    assert db_session.get(LineItem, ord_lines[0]).received_qty == 0
    assert db_session.scalars(select(Receipt)).all() == []
