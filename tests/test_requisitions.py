from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.main import app
from app.models import LineItem, Requisition, RequisitionEvent
from app.services import requisitions as req_service
from tests.conftest import TEST_ENGINE


def _create_req(
    client,
    headers,
    title="CNC Drill Bits",
    vendor_name="Acme Tools",
    department="Tooling",
    needed_by="2026-12-15",
):
    return client.post(
        "/requisitions",
        headers=headers,
        json={
            "title": title,
            "vendor_name": vendor_name,
            "department": department,
            "needed_by": needed_by,
        },
    )


# ---------------------------------------------------------------------------
# 1. Permissions
# ---------------------------------------------------------------------------

def test_requester_can_create_and_read_own_requisition(client, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)

    create_resp = _create_req(client, r1_headers)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["owner_id"] == users["requester1"].id
    assert created["status"] == "draft"
    assert created["total"] == "0.00"

    detail_resp = client.get(f"/requisitions/{created['id']}", headers=r1_headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["title"] == "CNC Drill Bits"

    list_resp = client.get("/requisitions", headers=r1_headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1


def test_requester2_cannot_access_requester1_requisition(client, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    r2_headers = login_headers(users["requester2"].email)

    req_id = _create_req(client, r1_headers).json()["id"]
    line_id = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Endmill", "ordered_qty": 2, "unit_price": "25.00"},
    ).json()["id"]

    # Detail, PATCH, line add/edit/delete -> 404
    assert client.get(f"/requisitions/{req_id}", headers=r2_headers).status_code == 404
    assert (
        client.patch(
            f"/requisitions/{req_id}", headers=r2_headers, json={"title": "Stolen"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/requisitions/{req_id}/lines",
            headers=r2_headers,
            json={"description": "X", "ordered_qty": 1, "unit_price": "1.00"},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/requisitions/{req_id}/lines/{line_id}",
            headers=r2_headers,
            json={"ordered_qty": 9},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/requisitions/{req_id}/lines/{line_id}", headers=r2_headers
        ).status_code
        == 404
    )

    # Requester hitting archive -> 403 (role check runs first)
    assert (
        client.post(f"/requisitions/{req_id}/archive", headers=r2_headers).status_code
        == 403
    )


def test_approver_gets_403_creating_or_editing_requisition_or_line(
    client, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    approver_headers = login_headers(users["approver_5k"].email)

    req_id = _create_req(client, r1_headers).json()["id"]
    line_id = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Endmill", "ordered_qty": 2, "unit_price": "25.00"},
    ).json()["id"]

    assert _create_req(client, approver_headers).status_code == 403
    assert (
        client.patch(
            f"/requisitions/{req_id}",
            headers=approver_headers,
            json={"title": "Edited by approver"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/requisitions/{req_id}/lines",
            headers=approver_headers,
            json={"description": "X", "ordered_qty": 1, "unit_price": "1.00"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/requisitions/{req_id}/lines/{line_id}",
            headers=approver_headers,
            json={"ordered_qty": 5},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/requisitions/{req_id}/lines/{line_id}", headers=approver_headers
        ).status_code
        == 403
    )


def test_requester_gets_403_on_archive_and_restore(client, users, login_headers):
    r1_headers = login_headers(users["requester1"].email)
    req_id = _create_req(client, r1_headers).json()["id"]

    assert (
        client.post(f"/requisitions/{req_id}/archive", headers=r1_headers).status_code
        == 403
    )
    assert (
        client.post(f"/requisitions/{req_id}/restore", headers=r1_headers).status_code
        == 403
    )


# ---------------------------------------------------------------------------
# 2. Visibility
# ---------------------------------------------------------------------------

def test_approver_sees_submitted_but_not_others_drafts(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    approver_headers = login_headers(users["approver_5k"].email)

    draft_id = _create_req(client, r1_headers, title="Still Draft").json()["id"]
    submitted_id = _create_req(client, r1_headers, title="Ready for Review").json()[
        "id"
    ]

    sub_obj = db_session.get(Requisition, submitted_id)
    sub_obj.status = "submitted"
    db_session.commit()

    # Draft is invisible (404 on detail & archive, omitted from list)
    assert (
        client.get(f"/requisitions/{draft_id}", headers=approver_headers).status_code
        == 404
    )
    assert (
        client.post(
            f"/requisitions/{draft_id}/archive", headers=approver_headers
        ).status_code
        == 404
    )

    # Submitted is visible
    assert (
        client.get(
            f"/requisitions/{submitted_id}", headers=approver_headers
        ).status_code
        == 200
    )
    list_data = client.get("/requisitions", headers=approver_headers).json()
    assert list_data["total"] == 1
    assert list_data["items"][0]["id"] == submitted_id


def test_archived_hidden_by_default_and_shown_with_include_archived(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    approver_headers = login_headers(users["approver_5k"].email)

    req_id = _create_req(client, r1_headers).json()["id"]
    req_obj = db_session.get(Requisition, req_id)
    req_obj.status = "submitted"
    db_session.commit()

    assert (
        client.post(f"/requisitions/{req_id}/archive", headers=approver_headers).status_code
        == 200
    )

    assert client.get("/requisitions", headers=approver_headers).json()["total"] == 0
    assert (
        client.get(
            "/requisitions?include_archived=true", headers=approver_headers
        ).json()["total"]
        == 1
    )
    assert client.get("/requisitions", headers=r1_headers).json()["total"] == 0
    assert (
        client.get("/requisitions?include_archived=true", headers=r1_headers).json()[
            "total"
        ]
        == 1
    )


# ---------------------------------------------------------------------------
# 3. Pagination
# ---------------------------------------------------------------------------

def test_pagination_defaults_limits_validation_and_ordering(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)

    # Invalid pagination parameters -> 422
    for query in ("page=0", "page=-1", "page_size=0", "page_size=-5", "page_size=101", "page=abc", "page_size=xyz"):
        assert (
            client.get(f"/requisitions?{query}", headers=r1_headers).status_code == 422
        )

    # Default page=1, page_size=20
    empty_resp = client.get("/requisitions", headers=r1_headers).json()
    assert empty_resp["page"] == 1
    assert empty_resp["page_size"] == 20
    assert empty_resp["total"] == 0

    # Max page_size=100 is allowed
    assert (
        client.get("/requisitions?page=1&page_size=100", headers=r1_headers).status_code
        == 200
    )

    # Stable ordering: newest created_at first, id DESC as tie-breaker
    r1_id = _create_req(client, r1_headers, title="Oldest").json()["id"]
    r2_id = _create_req(client, r1_headers, title="Tie Lower ID").json()["id"]
    r3_id = _create_req(client, r1_headers, title="Tie Higher ID").json()["id"]

    t_tie = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    db_session.get(Requisition, r1_id).created_at = t_tie - timedelta(minutes=10)
    db_session.get(Requisition, r2_id).created_at = t_tie
    db_session.get(Requisition, r3_id).created_at = t_tie
    db_session.commit()

    page1 = client.get("/requisitions?page=1&page_size=2", headers=r1_headers).json()
    assert page1["total"] == 3
    assert [item["id"] for item in page1["items"]] == [r3_id, r2_id]

    page2 = client.get("/requisitions?page=2&page_size=2", headers=r1_headers).json()
    assert [item["id"] for item in page2["items"]] == [r1_id]


# ---------------------------------------------------------------------------
# 4. Validation
# ---------------------------------------------------------------------------

def test_validation_rejects_bad_inputs_and_forbidden_fields(
    client, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)

    # Blank title or vendor
    assert (
        _create_req(client, r1_headers, title="   ").status_code == 422
    )
    assert (
        _create_req(client, r1_headers, vendor_name="").status_code == 422
    )
    # Unknown field on requisition create
    assert (
        client.post(
            "/requisitions",
            headers=r1_headers,
            json={
                "title": "Valid",
                "vendor_name": "Valid",
                "department": "Ops",
                "needed_by": "2026-12-15",
                "unknown_field": "nope",
            },
        ).status_code
        == 422
    )

    req_id = _create_req(client, r1_headers).json()["id"]

    # Line item validation failures
    bad_lines = [
        {"description": "A", "ordered_qty": 0, "unit_price": "10.00"},
        {"description": "A", "ordered_qty": -2, "unit_price": "10.00"},
        {"description": "A", "ordered_qty": 1, "unit_price": "-0.01"},
        {"description": "A", "ordered_qty": 1, "unit_price": "10.123"},
        {"description": "A", "ordered_qty": 1, "unit_price": "10.00", "received_qty": 0},
        {"description": "A", "ordered_qty": 1, "unit_price": "10.00", "extra": 123},
    ]
    for payload in bad_lines:
        resp = client.post(
            f"/requisitions/{req_id}/lines", headers=r1_headers, json=payload
        )
        assert resp.status_code == 422, f"Expected 422 for {payload}, got {resp.status_code}"


# ---------------------------------------------------------------------------
# 5. PATCH behavior
# ---------------------------------------------------------------------------

def test_patch_preserves_omitted_rejects_empty_and_skips_noop_events(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    req_id = _create_req(
        client,
        r1_headers,
        title="Original Title",
        vendor_name="Original Vendor",
        department="Machining",
        needed_by="2026-12-20",
    ).json()["id"]

    # Empty body -> 422
    assert (
        client.patch(f"/requisitions/{req_id}", headers=r1_headers, json={}).status_code
        == 422
    )

    # No-op PATCH -> 200, writes NO event
    noop_resp = client.patch(
        f"/requisitions/{req_id}",
        headers=r1_headers,
        json={"title": "Original Title"},
    )
    assert noop_resp.status_code == 200
    events = db_session.scalars(
        select(RequisitionEvent).where(RequisitionEvent.requisition_id == req_id)
    ).all()
    assert len(events) == 1  # only 'created'

    # Partial PATCH -> preserves omitted fields, records only changed fields
    upd_resp = client.patch(
        f"/requisitions/{req_id}",
        headers=r1_headers,
        json={"title": "Updated Title", "vendor_name": "Original Vendor"},
    )
    assert upd_resp.status_code == 200
    body = upd_resp.json()
    assert body["title"] == "Updated Title"
    assert body["vendor_name"] == "Original Vendor"
    assert body["department"] == "Machining"
    assert body["needed_by"] == "2026-12-20"

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == req_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    assert len(events) == 2
    assert events[1].event_type == "updated"
    assert events[1].changes == {
        "title": {"old": "Original Title", "new": "Updated Title"}
    }


# ---------------------------------------------------------------------------
# 6. Archive / Restore
# ---------------------------------------------------------------------------

def test_archive_and_restore_happy_path_and_409_conflicts(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    approver_headers = login_headers(users["approver_5k"].email)

    req_id = _create_req(client, r1_headers).json()["id"]
    db_session.get(Requisition, req_id).status = "submitted"
    db_session.commit()

    # Restoring non-archived -> 409
    assert (
        client.post(
            f"/requisitions/{req_id}/restore", headers=approver_headers
        ).status_code
        == 409
    )

    # Archive -> 200
    arch = client.post(f"/requisitions/{req_id}/archive", headers=approver_headers)
    assert arch.status_code == 200
    assert arch.json()["archived_at"] is not None

    # Archiving twice -> 409
    assert (
        client.post(
            f"/requisitions/{req_id}/archive", headers=approver_headers
        ).status_code
        == 409
    )

    # Restore -> 200
    rest = client.post(f"/requisitions/{req_id}/restore", headers=approver_headers)
    assert rest.status_code == 200
    assert rest.json()["archived_at"] is None


# ---------------------------------------------------------------------------
# 7. Line items
# ---------------------------------------------------------------------------

def test_line_items_crud_in_draft_and_409_when_not_draft(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    req_id = _create_req(client, r1_headers).json()["id"]

    # Add
    add_resp = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Bearing", "ordered_qty": 4, "unit_price": "12.50"},
    )
    assert add_resp.status_code == 201
    line = add_resp.json()
    assert line["received_qty"] == 0
    line_id = line["id"]

    # Edit
    edit_resp = client.patch(
        f"/requisitions/{req_id}/lines/{line_id}",
        headers=r1_headers,
        json={"ordered_qty": 6},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["ordered_qty"] == 6

    # Remove
    del_resp = client.delete(
        f"/requisitions/{req_id}/lines/{line_id}", headers=r1_headers
    )
    assert del_resp.status_code == 204

    # Add another line, then move status out of draft -> all 3 give 409
    line2_id = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Gasket", "ordered_qty": 2, "unit_price": "5.00"},
    ).json()["id"]

    db_session.get(Requisition, req_id).status = "submitted"
    db_session.commit()

    assert (
        client.post(
            f"/requisitions/{req_id}/lines",
            headers=r1_headers,
            json={"description": "New", "ordered_qty": 1, "unit_price": "1.00"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/requisitions/{req_id}/lines/{line2_id}",
            headers=r1_headers,
            json={"ordered_qty": 5},
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"/requisitions/{req_id}/lines/{line2_id}", headers=r1_headers
        ).status_code
        == 409
    )


# ---------------------------------------------------------------------------
# 8. Totals & N+1 query count
# ---------------------------------------------------------------------------

def test_totals_exact_decimal_and_no_n_plus_one(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)

    # Empty requisition has "0.00"
    empty_id = _create_req(client, r1_headers, title="Empty Req").json()["id"]
    assert client.get(f"/requisitions/{empty_id}", headers=r1_headers).json()["total"] == "0.00"

    # 3 * 19.99 + 2 * 5.50 = 59.97 + 11.00 = 70.97
    calc_id = _create_req(client, r1_headers, title="Calc Req").json()["id"]
    client.post(
        f"/requisitions/{calc_id}/lines",
        headers=r1_headers,
        json={"description": "Item A", "ordered_qty": 3, "unit_price": "19.99"},
    )
    client.post(
        f"/requisitions/{calc_id}/lines",
        headers=r1_headers,
        json={"description": "Item B", "ordered_qty": 2, "unit_price": "5.50"},
    )

    detail_total = client.get(f"/requisitions/{calc_id}", headers=r1_headers).json()["total"]
    assert detail_total == "70.97"

    list_items = client.get("/requisitions", headers=r1_headers).json()["items"]
    totals_by_id = {item["id"]: item["total"] for item in list_items}
    assert totals_by_id[calc_id] == detail_total
    assert totals_by_id[empty_id] == "0.00"

    # Count SQL statements for list with 2 requisitions vs 10 requisitions
    def _count_list_queries() -> int:
        count = 0

        def _before_execute(conn, cursor, statement, parameters, context, executemany):
            nonlocal count
            count += 1

        event.listen(TEST_ENGINE, "before_cursor_execute", _before_execute)
        try:
            resp = client.get("/requisitions?page=1&page_size=20", headers=r1_headers)
            assert resp.status_code == 200
        finally:
            event.remove(TEST_ENGINE, "before_cursor_execute", _before_execute)
        return count

    queries_with_2 = _count_list_queries()

    # Add 8 more requisitions (total 10), each with a line item
    for i in range(8):
        rid = _create_req(client, r1_headers, title=f"Extra {i}").json()["id"]
        client.post(
            f"/requisitions/{rid}/lines",
            headers=r1_headers,
            json={"description": f"Part {i}", "ordered_qty": 1, "unit_price": "10.00"},
        )

    queries_with_10 = _count_list_queries()
    assert queries_with_10 == queries_with_2


# ---------------------------------------------------------------------------
# 9. Audit events
# ---------------------------------------------------------------------------

def test_audit_events_structure_types_and_ordering(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    approver = users["approver_5k"]
    r1_headers = login_headers(r1.email)
    approver_headers = login_headers(approver.email)

    req_id = _create_req(
        client, r1_headers, title="Audit Req", needed_by="2026-12-25"
    ).json()["id"]
    client.patch(
        f"/requisitions/{req_id}",
        headers=r1_headers,
        json={"title": "Audit Req Updated", "needed_by": "2026-12-30"},
    )
    line_id = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Bolt", "ordered_qty": 2, "unit_price": "45.50"},
    ).json()["id"]
    client.patch(
        f"/requisitions/{req_id}/lines/{line_id}",
        headers=r1_headers,
        json={"unit_price": "50.00"},
    )
    client.delete(f"/requisitions/{req_id}/lines/{line_id}", headers=r1_headers)

    db_session.get(Requisition, req_id).status = "submitted"
    db_session.commit()
    client.post(f"/requisitions/{req_id}/archive", headers=approver_headers)
    client.post(f"/requisitions/{req_id}/restore", headers=approver_headers)

    events = db_session.scalars(
        select(RequisitionEvent)
        .where(RequisitionEvent.requisition_id == req_id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()

    assert [(e.event_type, e.entity_type, e.actor_id) for e in events] == [
        ("created", "requisition", r1.id),
        ("updated", "requisition", r1.id),
        ("created", "line_item", r1.id),
        ("updated", "line_item", r1.id),
        ("deleted", "line_item", r1.id),
        ("archived", "requisition", approver.id),
        ("restored", "requisition", approver.id),
    ]

    # Every line event points to the parent requisition_id
    assert all(e.requisition_id == req_id for e in events)

    # Dates are ISO strings and money is decimal string, never float
    assert events[0].changes["needed_by"] == "2026-12-25"
    assert events[1].changes["needed_by"] == {"old": "2026-12-25", "new": "2026-12-30"}
    assert events[2].changes["unit_price"] == "45.50"
    assert isinstance(events[2].changes["unit_price"], str)
    assert events[3].changes["unit_price"] == {"old": "45.50", "new": "50.00"}
    assert events[4].changes["unit_price"] == "50.00"

    # Verify no float anywhere in any event's changes
    def _assert_no_floats(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                _assert_no_floats(v)
        elif isinstance(obj, list):
            for v in obj:
                _assert_no_floats(v)
        else:
            assert not isinstance(obj, float), f"Found unexpected float in changes: {obj}"

    for e in events:
        _assert_no_floats(e.changes)


# ---------------------------------------------------------------------------
# 10. Transaction atomicity
# ---------------------------------------------------------------------------

def test_transaction_atomicity_rolls_back_when_record_event_fails(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)

    # Seed one valid requisition before monkeypatching record_event
    req_id = _create_req(client, r1_headers, title="Safe Title").json()["id"]

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated audit failure")

    monkeypatch.setattr(req_service, "record_event", _boom)

    # raise_server_exceptions=False lets us assert a 500 response instead of
    # having the exception re-raised inside the test.
    with TestClient(app, raise_server_exceptions=False) as unsafe_client:
        # 1. Create fails -> no new requisition saved
        create_resp = _create_req(unsafe_client, r1_headers, title="Should Rollback")
        assert create_resp.status_code == 500
        db_session.expire_all()
        titles = [r.title for r in db_session.scalars(select(Requisition)).all()]
        assert titles == ["Safe Title"]

        # 2. PATCH fails -> title remains "Safe Title"
        patch_resp = unsafe_client.patch(
            f"/requisitions/{req_id}",
            headers=r1_headers,
            json={"title": "Should Not Persist"},
        )
        assert patch_resp.status_code == 500
        db_session.expire_all()
        assert db_session.get(Requisition, req_id).title == "Safe Title"

        # 3. Line add fails -> no line item saved
        line_resp = unsafe_client.post(
            f"/requisitions/{req_id}/lines",
            headers=r1_headers,
            json={"description": "Should Rollback", "ordered_qty": 1, "unit_price": "9.99"},
        )
        assert line_resp.status_code == 500
        db_session.expire_all()
        assert db_session.scalars(select(LineItem)).all() == []

        # 4. No audit events were written by the failed requests
        # (only the 'created' event from the seed requisition exists)
        events = db_session.scalars(select(RequisitionEvent)).all()
        assert len(events) == 1
        assert events[0].event_type == "created"
