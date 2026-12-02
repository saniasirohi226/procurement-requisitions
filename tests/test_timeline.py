from datetime import date, datetime, timedelta, timezone

from sqlalchemy import event

from app.models import Requisition, RequisitionEvent


def _create_req(client, headers, *, title="Timeline Req"):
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


def test_timeline_visibility_and_archived_readability(
    client, users, login_headers
):
    r1_headers = login_headers(users["requester1"].email)
    r2_headers = login_headers(users["requester2"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    draft_id = _create_req(client, r1_headers, title="Hidden Draft")
    client.post(
        f"/requisitions/{draft_id}/lines",
        headers=r1_headers,
        json={"description": "Motor", "ordered_qty": 1, "unit_price": "100.00"},
    )

    # Unauthenticated -> 401; other requester -> 404; approver on other's draft -> 404
    assert client.get(f"/requisitions/{draft_id}/timeline").status_code == 401
    assert client.get(f"/requisitions/{draft_id}/timeline", headers=r2_headers).status_code == 404
    assert client.get(f"/requisitions/{draft_id}/timeline", headers=a5k_headers).status_code == 404

    # Owner can read draft timeline
    owner_tl = client.get(f"/requisitions/{draft_id}/timeline", headers=r1_headers)
    assert owner_tl.status_code == 200
    assert [e["event_type"] for e in owner_tl.json()["items"]] == ["created", "created"]

    # After submit & archive, both owner and approver can still read timeline (200)
    assert client.post(f"/requisitions/{draft_id}/submit", headers=r1_headers).status_code == 200
    assert client.post(f"/requisitions/{draft_id}/archive", headers=a5k_headers).status_code == 200

    assert client.get(f"/requisitions/{draft_id}/timeline", headers=r2_headers).status_code == 404
    arch_tl = client.get(f"/requisitions/{draft_id}/timeline", headers=a5k_headers)
    assert arch_tl.status_code == 200
    assert [e["event_type"] for e in arch_tl.json()["items"]] == [
        "created",
        "created",
        "status_change",
        "archived",
    ]


def test_timeline_entry_shape_chronological_tiebreak_and_disallowed_methods(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    a5k = users["approver_5k"]
    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    req = Requisition(
        owner_id=r1.id,
        title="Ordered Tiebreak",
        vendor_name="Vendor",
        department="Ops",
        needed_by=date(2026, 12, 20),
        status="submitted",
    )
    db_session.add(req)
    db_session.flush()

    same_ts = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    e1 = RequisitionEvent(
        requisition_id=req.id,
        actor_id=r1.id,
        event_type="created",
        entity_type="requisition",
        changes={"title": "Ordered Tiebreak", "total": "45.50"},
        created_at=same_ts,
    )
    e2 = RequisitionEvent(
        requisition_id=req.id,
        actor_id=a5k.id,
        event_type="rejection",
        entity_type="requisition",
        old_status="submitted",
        new_status="draft",
        reason="Missing quote",
        created_at=same_ts,
    )
    e3 = RequisitionEvent(
        requisition_id=req.id,
        actor_id=r1.id,
        event_type="comment",
        entity_type="requisition",
        changes={"body": "Updated vendor quote attached"},
        created_at=same_ts + timedelta(seconds=5),
    )
    db_session.add_all([e1, e2, e3])
    db_session.commit()

    resp = client.get(f"/requisitions/{req.id}/timeline", headers=a5k_headers)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert [i["id"] for i in items] == [e1.id, e2.id, e3.id]

    assert set(items[0].keys()) == {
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
    assert items[0]["actor_email"] == r1.email
    assert items[0]["actor_role"] == "requester"
    assert items[0]["changes"] == {"title": "Ordered Tiebreak", "total": "45.50"}

    assert items[1]["actor_email"] == a5k.email
    assert items[1]["actor_role"] == "approver"
    assert items[1]["old_status"] == "submitted"
    assert items[1]["new_status"] == "draft"
    assert items[1]["reason"] == "Missing quote"

    assert items[2]["event_type"] == "comment"
    assert items[2]["changes"] == {"body": "Updated vendor quote attached"}

    # Timeline & events must not allow write/delete methods
    for path in (f"/requisitions/{req.id}/timeline", f"/requisitions/{req.id}/events"):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert (
                client.request(method, path, headers=a5k_headers, json={}).status_code
                in (404, 405)
            )


def test_timeline_uses_single_query_for_events(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)
    engine = db_session.get_bind()

    req = Requisition(
        owner_id=r1.id,
        title="Query Count TL",
        vendor_name="Vendor",
        department="Ops",
        needed_by=date(2026, 12, 20),
        status="submitted",
    )
    db_session.add(req)
    db_session.flush()
    db_session.add(
        RequisitionEvent(
            requisition_id=req.id,
            actor_id=r1.id,
            event_type="created",
            entity_type="requisition",
            changes={"title": "Query Count TL"},
        )
    )
    db_session.commit()

    def _count_event_queries() -> int:
        stmts: list[str] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            if "requisition_events" in statement.lower():
                stmts.append(statement)

        event.listen(engine, "before_cursor_execute", _before)
        try:
            resp = client.get(f"/requisitions/{req.id}/timeline", headers=a5k_headers)
            assert resp.status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", _before)
        return len(stmts)

    count_1 = _count_event_queries()
    assert count_1 == 1

    db_session.add_all(
        [
            RequisitionEvent(
                requisition_id=req.id,
                actor_id=a5k.id if i % 2 else r1.id,
                event_type="comment",
                entity_type="requisition",
                changes={"body": f"Note {i}"},
            )
            for i in range(9)
        ]
    )
    db_session.commit()

    count_10 = _count_event_queries()
    assert count_10 == count_1 == 1
