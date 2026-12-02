import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import event, select

from app.config import CORS_ORIGINS
from app.models import LineItem, Requisition, RequisitionApprover, RequisitionEvent
from app.services import lifecycle as lifecycle_service
from app.services import overdue as overdue_service


def _seed_requisition(
    db_session,
    *,
    owner_id: int,
    title: str,
    vendor_name: str = "Acme Supply",
    department: str = "Engineering",
    needed_by: date = date(2026, 12, 20),
    status: str = "submitted",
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


def test_bulk_approve_mixed_batch_repeat_and_events(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)

    under = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Under Limit",
        status="submitted",
        lines=[("Item A", 1, Decimal("1000.00"), 0)],
    )
    at_limit = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="At 5k Limit",
        status="submitted",
        lines=[("Item B", 1, Decimal("5000.00"), 0)],
    )
    over_limit = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Over Limit",
        status="submitted",
        lines=[("Item C", 1, Decimal("5000.01"), 0)],
    )
    db_session.commit()

    # Order intentionally puts over_limit between approved items to verify order preservation
    resp = client.post(
        "/requisitions/bulk-approve",
        headers=a5k_headers,
        json={"ids": [under.id, over_limit.id, at_limit.id]},
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["summary"] == {"requested": 3, "approved": 2, "refused": 1}
    assert [r["id"] for r in body["results"]] == [under.id, over_limit.id, at_limit.id]
    assert [r["outcome"] for r in body["results"]] == [
        "approved",
        "exceeds_limit",
        "approved",
    ]
    assert body["results"][0]["title"] == "Under Limit"
    assert body["results"][2]["title"] == "At 5k Limit"
    assert body["results"][1]["title"] == "Over Limit"
    assert "5000.01" in body["results"][1]["message"]
    assert "exceeds your approval limit of 5000.00" in body["results"][1]["message"]

    # Persistence check
    db_session.expire_all()
    assert db_session.get(Requisition, under.id).status == "approved"
    assert db_session.get(Requisition, at_limit.id).status == "approved"
    assert db_session.get(Requisition, over_limit.id).status == "submitted"

    # Exactly one status_change event per approved item and none for refused
    for approved_id in (under.id, at_limit.id):
        events = db_session.scalars(
            select(RequisitionEvent).where(RequisitionEvent.requisition_id == approved_id)
        ).all()
        assert len(events) == 1
        assert events[0].event_type == "status_change"
        assert events[0].old_status == "submitted"
        assert events[0].new_status == "approved"

    refused_events = db_session.scalars(
        select(RequisitionEvent).where(RequisitionEvent.requisition_id == over_limit.id)
    ).all()
    assert refused_events == []

    # Repeating the same batch: previously approved items now report invalid_state
    repeat = client.post(
        "/requisitions/bulk-approve",
        headers=a5k_headers,
        json={"ids": [under.id, at_limit.id]},
    )
    assert repeat.status_code == 200
    repeat_body = repeat.json()
    assert repeat_body["summary"] == {"requested": 2, "approved": 0, "refused": 2}
    assert [r["outcome"] for r in repeat_body["results"]] == [
        "invalid_state",
        "invalid_state",
    ]


def test_bulk_approve_outcomes_dedup_validation_and_isolation(
    client, db_session, users, login_headers, monkeypatch
):
    r1 = users["requester1"]
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]

    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    other_draft = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Secret Draft",
        status="draft",
        lines=[("Part", 1, Decimal("10.00"), 0)],
    )
    already_approved = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Already Approved",
        status="approved",
        lines=[("Part", 1, Decimal("10.00"), 0)],
    )
    archived_sub = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Archived Sub",
        status="submitted",
        archived_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        lines=[("Part", 1, Decimal("10.00"), 0)],
    )
    other_approver = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Assigned Elsewhere",
        status="submitted",
        lines=[("Part", 1, Decimal("10.00"), 0)],
        approver_ids=[a50k.id],
    )
    valid_ok = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Valid Sub",
        status="submitted",
        lines=[("Part", 1, Decimal("100.00"), 0)],
    )
    boom_item = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Boom Item",
        status="submitted",
        lines=[("Part", 1, Decimal("100.00"), 0)],
    )
    after_boom = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="After Boom",
        status="submitted",
        lines=[("Part", 1, Decimal("100.00"), 0)],
    )
    db_session.commit()

    # Role & input validation
    assert (
        client.post(
            "/requisitions/bulk-approve",
            headers=r1_headers,
            json={"ids": [valid_ok.id]},
        ).status_code
        == 403
    )

    for bad_ids in (
        [],
        list(range(1, 52)),
        [None],
        [True],
        ["1"],
        [1.5],
        [valid_ok.id, "1"],
    ):
        assert (
            client.post(
                "/requisitions/bulk-approve",
                headers=a5k_headers,
                json={"ids": bad_ids},
            ).status_code
            == 422
        )

    # Deduplication preserves first occurrence + mixed refusal outcomes
    mixed = client.post(
        "/requisitions/bulk-approve",
        headers=a5k_headers,
        json={
            "ids": [
                999999,
                other_draft.id,
                already_approved.id,
                archived_sub.id,
                other_approver.id,
                valid_ok.id,
                999999,
                valid_ok.id,
            ]
        },
    )
    assert mixed.status_code == 200
    mixed_body = mixed.json()
    assert mixed_body["summary"] == {"requested": 6, "approved": 1, "refused": 5}
    assert [r["id"] for r in mixed_body["results"]] == [
        999999,
        other_draft.id,
        already_approved.id,
        archived_sub.id,
        other_approver.id,
        valid_ok.id,
    ]
    assert [r["outcome"] for r in mixed_body["results"]] == [
        "not_found",
        "not_found",
        "invalid_state",
        "invalid_state",
        "not_eligible",
        "approved",
    ]
    assert mixed_body["results"][0]["title"] is None
    assert mixed_body["results"][1]["title"] is None
    assert mixed_body["results"][2]["title"] == "Already Approved"
    assert mixed_body["results"][3]["title"] == "Archived Sub"
    assert mixed_body["results"][4]["title"] == "Assigned Elsewhere"

    # Unexpected exception in one item rolls back cleanly and keeps processing later items
    orig_record_event = lifecycle_service.record_event

    def flaky_record_event(db, *args, **kwargs):
        if kwargs.get("requisition_id") == boom_item.id:
            raise RuntimeError("Simulated audit write error")
        return orig_record_event(db, *args, **kwargs)

    monkeypatch.setattr(lifecycle_service, "record_event", flaky_record_event)

    resilient = client.post(
        "/requisitions/bulk-approve",
        headers=a5k_headers,
        json={"ids": [boom_item.id, after_boom.id]},
    )
    assert resilient.status_code == 200
    res_body = resilient.json()
    assert res_body["summary"] == {"requested": 2, "approved": 1, "refused": 1}
    assert res_body["results"][0] == {
        "id": boom_item.id,
        "title": "Boom Item",
        "outcome": "error",
        "message": "Could not be processed; nothing was changed for this requisition",
    }
    assert res_body["results"][1]["id"] == after_boom.id
    assert res_body["results"][1]["outcome"] == "approved"

    db_session.expire_all()
    assert db_session.get(Requisition, boom_item.id).status == "submitted"
    assert db_session.get(Requisition, after_boom.id).status == "approved"


def test_csv_export_auth_headers_rows_sanitization_and_cors(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1 = users["requester1"]
    r2 = users["requester2"]
    a5k = users["approver_5k"]

    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    # Auth checks + empty export header-only check
    assert client.get("/exports/open-commitments.csv").status_code == 401
    assert client.get("/exports/open-commitments.csv", headers=r1_headers).status_code == 403

    empty_resp = client.get("/exports/open-commitments.csv", headers=a5k_headers)
    assert empty_resp.status_code == 200
    assert empty_resp.content.startswith(b"\xef\xbb\xbf")
    empty_rows = list(csv.reader(io.StringIO(empty_resp.content.decode("utf-8-sig"), newline="")))
    assert empty_rows == [
        [
            "requisition_id",
            "title",
            "vendor_name",
            "department",
            "owner_email",
            "total",
            "needed_by",
            "overdue",
            "archived",
        ]
    ]

    # Non-ordered statuses should be excluded from export
    for st in ("draft", "submitted", "approved", "received"):
        _seed_requisition(
            db_session,
            owner_id=r1.id,
            title=f"Skip {st}",
            status=st,
            received_at=datetime(2026, 12, 3, tzinfo=timezone.utc) if st == "received" else None,
            lines=[("X", 1, Decimal("50.00"), 1 if st == "received" else 0)],
        )

    # Ordered rows covering sorting (needed_by asc, id asc), overdue, archived, CSV quoting, formula escaping
    ord_later = _seed_requisition(
        db_session,
        owner_id=r2.id,
        title="=SUM(A1:A2), \"Quoted\"\nLine2",
        vendor_name="+VendorCo",
        department="-Ops",
        needed_by=date(2026, 12, 15),
        status="ordered",
        lines=[("Widget", 10, Decimal("123.45"), 0)],  # 1234.50
    )
    ord_early_first = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="@cmd|calc",
        vendor_name="Normal Vendor",
        department="Engineering",
        needed_by=date(2026, 12, 9),
        status="ordered",
        archived_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
        lines=[("Cable", 2, Decimal("10.00"), 0)],  # overdue=yes, archived=yes
    )
    ord_early_second = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Same Date Second",
        vendor_name="Vendor Two",
        department="Finance",
        needed_by=date(2026, 12, 9),
        status="ordered",
        lines=[("Plug", 3, Decimal("5.00"), 3)],  # fully received qty so overdue=no
    )
    db_session.commit()

    allowed_origin = CORS_ORIGINS[0]
    resp = client.get(
        "/exports/open-commitments.csv",
        headers={**a5k_headers, "Origin": allowed_origin},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        resp.headers["content-disposition"]
        == 'attachment; filename="open-commitments-2026-12-10.csv"'
    )
    expose_headers = resp.headers.get("access-control-expose-headers", "")
    assert "Content-Disposition" in [h.strip() for h in expose_headers.split(",")]
    assert resp.content.startswith(b"\xef\xbb\xbf")

    parsed = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"), newline="")))
    assert len(parsed) == 4
    assert parsed[0] == [
        "requisition_id",
        "title",
        "vendor_name",
        "department",
        "owner_email",
        "total",
        "needed_by",
        "overdue",
        "archived",
    ]
    assert parsed[1] == [
        str(ord_early_first.id),
        "'@cmd|calc",
        "Normal Vendor",
        "Engineering",
        r1.email,
        "20.00",
        "2026-12-09",
        "yes",
        "yes",
    ]
    assert parsed[2] == [
        str(ord_early_second.id),
        "Same Date Second",
        "Vendor Two",
        "Finance",
        r1.email,
        "15.00",
        "2026-12-09",
        "no",
        "no",
    ]
    assert parsed[3] == [
        str(ord_later.id),
        "'=SUM(A1:A2), \"Quoted\"\nLine2",
        "'+VendorCo",
        "'-Ops",
        r2.email,
        "1234.50",
        "2026-12-15",
        "no",
        "no",
    ]


def test_csv_export_uses_one_requisitions_query(client, db_session, users, login_headers):
    r1_id = users["requester1"].id
    a5k_headers = login_headers(users["approver_5k"].email)
    engine = db_session.get_bind()

    def _count_export_requisition_queries() -> int:
        statements: list[str] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            if "requisitions" in statement.lower():
                statements.append(statement)

        event.listen(engine, "before_cursor_execute", _before)
        try:
            resp = client.get("/exports/open-commitments.csv", headers=a5k_headers)
            assert resp.status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", _before)
        return len(statements)

    _seed_requisition(
        db_session,
        owner_id=r1_id,
        title="Ordered 0",
        status="ordered",
        lines=[("Item", 1, Decimal("10.00"), 0)],
    )
    db_session.commit()

    count_1 = _count_export_requisition_queries()
    assert count_1 == 1

    for i in range(1, 10):
        _seed_requisition(
            db_session,
            owner_id=r1_id,
            title=f"Ordered {i}",
            status="ordered",
            lines=[("Item", i + 1, Decimal("10.00"), 0)],
        )
    db_session.commit()

    count_10 = _count_export_requisition_queries()
    assert count_10 == count_1 == 1
