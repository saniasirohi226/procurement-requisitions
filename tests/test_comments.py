from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Requisition, RequisitionEvent
from app.services import requisitions as req_service


def _create_req(client, headers, *, title="Comment Req"):
    resp = client.post(
        "/requisitions",
        headers=headers,
        json={
            "title": title,
            "vendor_name": "Acme",
            "department": "Engineering",
            "needed_by": "2026-12-25",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_comments_create_timeline_order_shape_and_persistence(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    a5k = users["approver_5k"]
    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    req_id = _create_req(client, r1_headers, title="Discuss Laptop")
    line_resp = client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Laptop", "ordered_qty": 1, "unit_price": "900.00"},
    )
    assert line_resp.status_code == 201

    # Owner comments on own Draft -> 201
    c1 = client.post(
        f"/requisitions/{req_id}/comments",
        headers=r1_headers,
        json={"body": "  First note on draft  "},
    )
    assert c1.status_code == 201
    c1_body = c1.json()
    assert set(c1_body.keys()) == {
        "id",
        "requisition_id",
        "actor_id",
        "actor_email",
        "actor_role",
        "event_type",
        "entity_type",
        "old_status",
        "new_status",
        "reason",
        "changes",
        "created_at",
    }
    assert c1_body["requisition_id"] == req_id
    assert c1_body["actor_id"] == r1.id
    assert c1_body["actor_email"] == r1.email
    assert c1_body["actor_role"] == "requester"
    assert c1_body["event_type"] == "comment"
    assert c1_body["entity_type"] == "requisition"
    assert c1_body["old_status"] is None
    assert c1_body["new_status"] is None
    assert c1_body["reason"] is None
    assert c1_body["changes"] == {"body": "First note on draft"}

    # No status or version change from commenting
    db_session.expire_all()
    req_obj = db_session.get(Requisition, req_id)
    assert req_obj.status == "draft"
    assert req_obj.version == 1

    # Submit, then approver comments -> 201
    assert client.post(f"/requisitions/{req_id}/submit", headers=r1_headers).status_code == 200
    c2 = client.post(
        f"/requisitions/{req_id}/comments",
        headers=a5k_headers,
        json={"body": "Checked budget"},
    )
    assert c2.status_code == 201
    c2_body = c2.json()
    assert c2_body["actor_id"] == a5k.id
    assert c2_body["actor_email"] == a5k.email
    assert c2_body["actor_role"] == "approver"
    assert c2_body["event_type"] == "comment"
    assert c2_body["entity_type"] == "requisition"
    assert c2_body["changes"] == {"body": "Checked budget"}

    db_session.expire_all()
    req_obj = db_session.get(Requisition, req_id)
    assert req_obj.status == "submitted"
    assert req_obj.version == 2

    # Exactly 1 comment event per post in DB
    comment_events = db_session.scalars(
        select(RequisitionEvent)
        .where(
            RequisitionEvent.requisition_id == req_id,
            RequisitionEvent.event_type == "comment",
        )
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()
    assert len(comment_events) == 2
    assert all(e.entity_type == "requisition" for e in comment_events)
    assert [e.changes for e in comment_events] == [
        {"body": "First note on draft"},
        {"body": "Checked budget"},
    ]

    # Timeline preserves created_at, id ordering with existing + comment events & matches 201 payloads
    tl = client.get(f"/requisitions/{req_id}/timeline", headers=a5k_headers)
    assert tl.status_code == 200
    items = tl.json()["items"]
    assert [i["event_type"] for i in items] == [
        "created",
        "created",
        "comment",
        "status_change",
        "comment",
    ]
    assert items[2] == c1_body
    assert items[4] == c2_body
    assert [i["actor_role"] for i in items] == [
        "requester",
        "requester",
        "requester",
        "requester",
        "approver",
    ]


def test_comments_visibility_and_timeline_visibility_with_comments(
    client, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    r2_headers = login_headers(users["requester2"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    draft_id = _create_req(client, r1_headers, title="Private Draft")
    client.post(
        f"/requisitions/{draft_id}/lines",
        headers=r1_headers,
        json={"description": "Item", "ordered_qty": 1, "unit_price": "50.00"},
    )
    assert (
        client.post(
            f"/requisitions/{draft_id}/comments",
            headers=r1_headers,
            json={"body": "Owner draft note"},
        ).status_code
        == 201
    )

    # Unauthenticated -> 401; another requester -> 404; approver on draft -> 404
    assert (
        client.post(f"/requisitions/{draft_id}/comments", json={"body": "Anon"}).status_code
        == 401
    )
    assert (
        client.post(
            f"/requisitions/{draft_id}/comments",
            headers=r2_headers,
            json={"body": "Snooping"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/requisitions/{draft_id}/comments",
            headers=a5k_headers,
            json={"body": "Early approver"},
        ).status_code
        == 404
    )

    # Timeline visibility still blocks requester2 & approver on draft with comments
    assert client.get(f"/requisitions/{draft_id}/timeline", headers=r2_headers).status_code == 404
    assert client.get(f"/requisitions/{draft_id}/timeline", headers=a5k_headers).status_code == 404

    # Once submitted, approver can read timeline with comments; requester2 still gets 404
    assert client.post(f"/requisitions/{draft_id}/submit", headers=r1_headers).status_code == 200
    assert client.get(f"/requisitions/{draft_id}/timeline", headers=r2_headers).status_code == 404
    tl = client.get(f"/requisitions/{draft_id}/timeline", headers=a5k_headers)
    assert tl.status_code == 200
    assert any(
        i["event_type"] == "comment" and i["changes"] == {"body": "Owner draft note"}
        for i in tl.json()["items"]
    )


def test_comments_validation_html_archived_and_received(
    client, db_session, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    req_id = _create_req(client, r1_headers, title="Validation Req")
    client.post(
        f"/requisitions/{req_id}/lines",
        headers=r1_headers,
        json={"description": "Part", "ordered_qty": 2, "unit_price": "10.00"},
    )

    for bad_payload in (
        {},
        {"body": ""},
        {"body": "   \t\n  "},
        {"body": "a" * 2001},
        {"body": 123},
        {"body": ["hello"]},
        {"body": None},
        {"body": True},
        {"body": "valid", "extra": "forbidden"},
    ):
        assert (
            client.post(
                f"/requisitions/{req_id}/comments",
                headers=r1_headers,
                json=bad_payload,
            ).status_code
            == 422
        )

    # Exactly 2000 chars (even with outer spaces that trim to 2000) succeeds
    exact_2000 = "  " + ("z" * 2000) + "  "
    ok_2000 = client.post(
        f"/requisitions/{req_id}/comments",
        headers=r1_headers,
        json={"body": exact_2000},
    )
    assert ok_2000.status_code == 201
    assert ok_2000.json()["changes"] == {"body": "z" * 2000}

    # Plain-text HTML / ampersands stored verbatim without escaping or stripping
    xss_text = "<script>alert(1)</script>"
    amp_text = "a & b"
    ok_html = client.post(
        f"/requisitions/{req_id}/comments",
        headers=r1_headers,
        json={"body": f"  {xss_text}  "},
    )
    ok_amp = client.post(
        f"/requisitions/{req_id}/comments",
        headers=r1_headers,
        json={"body": amp_text},
    )
    assert ok_html.status_code == 201 and ok_html.json()["changes"] == {"body": xss_text}
    assert ok_amp.status_code == 201 and ok_amp.json()["changes"] == {"body": amp_text}

    tl_plain = client.get(f"/requisitions/{req_id}/timeline", headers=r1_headers).json()["items"]
    assert [e["changes"]["body"] for e in tl_plain if e["event_type"] == "comment"] == [
        "z" * 2000,
        xss_text,
        amp_text,
    ]

    # Submit, approve, order, receive -> received still accepts comments
    assert client.post(f"/requisitions/{req_id}/submit", headers=r1_headers).status_code == 200
    assert client.post(f"/requisitions/{req_id}/approve", headers=a5k_headers).status_code == 200
    assert client.post(f"/requisitions/{req_id}/order", headers=a5k_headers).status_code == 200
    line_id = client.get(f"/requisitions/{req_id}", headers=a5k_headers).json()["line_items"][0]["id"]
    assert (
        client.post(
            f"/requisitions/{req_id}/lines/{line_id}/receipts",
            headers=a5k_headers,
            json={"quantity": 2},
        ).status_code
        == 200
    )

    rec_comment = client.post(
        f"/requisitions/{req_id}/comments",
        headers=r1_headers,
        json={"body": "All items received in good condition"},
    )
    assert rec_comment.status_code == 201

    # Archived -> 409
    assert client.post(f"/requisitions/{req_id}/archive", headers=a5k_headers).status_code == 200
    arch_comment = client.post(
        f"/requisitions/{req_id}/comments",
        headers=a5k_headers,
        json={"body": "Should fail while archived"},
    )
    assert arch_comment.status_code == 409
    assert (
        arch_comment.json()["detail"]
        == "This requisition is archived. Restore it before doing anything else."
    )


def test_comments_atomicity_and_disallowed_methods(
    client, db_session, users, login_headers, monkeypatch
):
    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    req_id = _create_req(client, r1_headers, title="Atomic Comment Req")

    monkeypatch.setattr(
        req_service,
        "record_event",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Simulated audit failure")),
    )

    with TestClient(app, raise_server_exceptions=False) as unsafe:
        fail_resp = unsafe.post(
            f"/requisitions/{req_id}/comments",
            headers=r1_headers,
            json={"body": "Should not save"},
        )
        assert fail_resp.status_code == 500
        assert fail_resp.text == "Internal Server Error"
        assert "Traceback" not in fail_resp.text
        assert "RuntimeError" not in fail_resp.text
        assert "Simulated audit failure" not in fail_resp.text

    db_session.expire_all()
    comments = db_session.scalars(
        select(RequisitionEvent).where(
            RequisitionEvent.requisition_id == req_id,
            RequisitionEvent.event_type == "comment",
        )
    ).all()
    assert comments == []

    # No PUT, PATCH, DELETE routes for comments
    for path in (
        f"/requisitions/{req_id}/comments",
        f"/requisitions/{req_id}/comments/1",
    ):
        for method in ("PUT", "PATCH", "DELETE"):
            assert client.request(
                method, path, headers=a5k_headers, json={"body": "nope"}
            ).status_code in (404, 405)
