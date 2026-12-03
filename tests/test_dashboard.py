import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import event

from app.models import Requisition
from app.services import dashboard as dashboard_service
from app.services import overdue as overdue_service


def _create_draft(
    client,
    headers,
    *,
    title: str,
    department: str = "Engineering",
    needed_by: str = "2026-12-20",
    lines: list[dict] | None = None,
) -> tuple[int, list[int]]:
    resp = client.post(
        "/requisitions",
        headers=headers,
        json={
            "title": title,
            "vendor_name": "Acme Supply",
            "department": department,
            "needed_by": needed_by,
        },
    )
    assert resp.status_code == 201
    req_id = resp.json()["id"]
    line_ids = []
    for line in lines or []:
        lresp = client.post(
            f"/requisitions/{req_id}/lines",
            headers=headers,
            json=line,
        )
        assert lresp.status_code == 201
        line_ids.append(lresp.json()["id"])
    return req_id, line_ids


def _move_to(
    client,
    r_headers,
    a_headers,
    target_status: str,
    *,
    title: str,
    department: str = "Engineering",
    needed_by: str = "2026-12-20",
    lines: list[dict] | None = None,
) -> tuple[int, list[int]]:
    req_id, line_ids = _create_draft(
        client,
        r_headers,
        title=title,
        department=department,
        needed_by=needed_by,
        lines=lines or [{"description": "Item", "ordered_qty": 1, "unit_price": "10.00"}],
    )
    if target_status == "draft":
        return req_id, line_ids
    assert client.post(f"/requisitions/{req_id}/submit", headers=r_headers).status_code == 200
    if target_status == "submitted":
        return req_id, line_ids
    assert client.post(f"/requisitions/{req_id}/approve", headers=a_headers).status_code == 200
    if target_status == "approved":
        return req_id, line_ids
    assert client.post(f"/requisitions/{req_id}/order", headers=a_headers).status_code == 200
    return req_id, line_ids


def test_dashboard_empty_visibility_and_auth(
    client, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)  # Thursday; week starts 2026-12-07
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    assert client.get("/dashboard").status_code == 401

    r1_headers = login_headers(users["requester1"].email)
    r2_headers = login_headers(users["requester2"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    # Empty dashboard baseline
    empty_dash = client.get("/dashboard", headers=r1_headers)
    assert empty_dash.status_code == 200
    body = empty_dash.json()
    assert body["as_of"] == "2026-12-10"
    assert body["headline"] == {
        "awaiting_approval": 0,
        "open_commitments_value": "0.00",
        "overdue": 0,
        "received_this_week": 0,
    }
    assert body["by_status"] == [
        {"status": "draft", "count": 0},
        {"status": "submitted", "count": 0},
        {"status": "approved", "count": 0},
        {"status": "ordered", "count": 0},
        {"status": "received", "count": 0},
    ]
    assert body["by_department"] == []
    assert len(body["received_per_week"]) == 8
    assert [w["week_start"] for w in body["received_per_week"]] == [
        "2026-10-19",
        "2026-10-26",
        "2026-11-02",
        "2026-11-09",
        "2026-11-16",
        "2026-11-23",
        "2026-11-30",
        "2026-12-07",
    ]
    assert all(w["count"] == 0 for w in body["received_per_week"])

    # Create a Draft and an Ordered req for r1
    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "draft",
        title="R1 Private Draft",
        department="Ops",
        lines=[{"description": "Desk", "ordered_qty": 1, "unit_price": "25.00"}],
    )
    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="R1 Ordered",
        department="Ops",
        needed_by="2026-12-05",
        lines=[{"description": "Cable", "ordered_qty": 2, "unit_price": "15.00"}],
    )

    # Another requester with no requisitions still sees zeros
    r2_dash = client.get("/dashboard", headers=r2_headers).json()
    assert r2_dash["headline"] == {
        "awaiting_approval": 0,
        "open_commitments_value": "0.00",
        "overdue": 0,
        "received_this_week": 0,
    }
    assert r2_dash["by_department"] == []
    assert all(entry["count"] == 0 for entry in r2_dash["by_status"])

    # Approver sees r1's Ordered req, NOT r1's Draft
    a_dash = client.get("/dashboard", headers=a5k_headers).json()
    assert a_dash["by_status"] == [
        {"status": "draft", "count": 0},
        {"status": "submitted", "count": 0},
        {"status": "approved", "count": 0},
        {"status": "ordered", "count": 1},
        {"status": "received", "count": 0},
    ]
    assert a_dash["headline"]["open_commitments_value"] == "30.00"


def test_dashboard_headline_metrics_csv_match_and_alert_dismissal_independence(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)

    # Non-ordered statuses should not contribute to open_commitments_value or overdue
    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "draft",
        title="Draft Ignored",
        needed_by="2026-12-01",
        lines=[{"description": "X", "ordered_qty": 1, "unit_price": "999.00"}],
    )
    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "submitted",
        title="Sub Active",
        needed_by="2026-12-01",
        lines=[{"description": "X", "ordered_qty": 1, "unit_price": "500.00"}],
    )
    sub_arch_id, _ = _move_to(
        client,
        r1_headers,
        a5k_headers,
        "submitted",
        title="Sub Archived",
        needed_by="2026-12-01",
        lines=[{"description": "X", "ordered_qty": 1, "unit_price": "500.00"}],
    )
    assert client.post(f"/requisitions/{sub_arch_id}/archive", headers=a5k_headers).status_code == 200
    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "approved",
        title="Approved Past",
        needed_by="2026-12-01",
        lines=[{"description": "X", "ordered_qty": 1, "unit_price": "200.00"}],
    )

    # Ordered overdue (20.50) + ordered due today (10.47) + ordered archived past (40.00) = 70.97
    ord_overdue_id, _ = _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="Ordered Overdue",
        needed_by="2026-12-08",
        lines=[{"description": "Valve", "ordered_qty": 1, "unit_price": "20.50"}],
    )
    assert (
        client.put(
            f"/requisitions/{ord_overdue_id}/approvers/{a5k.id}", headers=a5k_headers
        ).status_code
        == 200
    )

    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="Ordered Due Today",
        needed_by="2026-12-10",
        lines=[{"description": "Sensor", "ordered_qty": 1, "unit_price": "10.47"}],
    )

    ord_arch_id, _ = _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="Ordered Archived Overdue",
        needed_by="2026-12-05",
        lines=[{"description": "Pump", "ordered_qty": 2, "unit_price": "20.00"}],
    )
    assert client.post(f"/requisitions/{ord_arch_id}/archive", headers=a5k_headers).status_code == 200

    # Received requisition (not ordered, not overdue)
    rec_id, rec_lines = _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="Already Received",
        needed_by="2026-12-01",
        lines=[{"description": "Bolt", "ordered_qty": 1, "unit_price": "300.00"}],
    )
    assert (
        client.post(
            f"/requisitions/{rec_id}/lines/{rec_lines[0]}/receipts",
            headers=a5k_headers,
            json={"quantity": 1},
        ).status_code
        == 200
    )

    dash = client.get("/dashboard", headers=a5k_headers).json()
    assert dash["headline"]["awaiting_approval"] == 1
    assert dash["headline"]["open_commitments_value"] == "70.97"
    assert isinstance(dash["headline"]["open_commitments_value"], str)

    # Compare open_commitments_value against sum of CSV export total column
    csv_resp = client.get("/exports/open-commitments.csv", headers=a5k_headers)
    assert csv_resp.status_code == 200
    csv_rows = list(csv.DictReader(io.StringIO(csv_resp.content.decode("utf-8-sig"), newline="")))
    csv_sum = sum((Decimal(row["total"]) for row in csv_rows), Decimal("0.00")).quantize(
        Decimal("0.01")
    )
    assert f"{csv_sum}" == dash["headline"]["open_commitments_value"]

    # Before dismissal: dashboard overdue equals GET /alerts count (excludes archived & due-today)
    alerts_before = client.get("/alerts", headers=a5k_headers).json()
    assert alerts_before["count"] == 1
    assert dash["headline"]["overdue"] == alerts_before["count"] == 1

    # Dismissing alert shrinks GET /alerts count to 0, but dashboard overdue stays 1
    assert client.post(f"/alerts/{ord_overdue_id}/dismiss", headers=a5k_headers).status_code == 200
    assert client.get("/alerts/count", headers=a5k_headers).json()["count"] == 0
    dash_after_dismiss = client.get("/dashboard", headers=a5k_headers).json()
    assert dash_after_dismiss["headline"]["overdue"] == 1


def test_dashboard_departments_and_weekly_receipt_boundaries(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)  # ISO week Monday = 2026-12-07
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1_headers = login_headers(users["requester1"].email)
    a5k_headers = login_headers(users["approver_5k"].email)

    # Department grouping: "IT", " it " (trimmed & case-folded), "Alpha" (2), "Beta" (1), "Ops" (1), archived "Legal" (excluded)
    _move_to(client, r1_headers, a5k_headers, "submitted", title="D1", department="IT")
    d2_id, _ = _move_to(client, r1_headers, a5k_headers, "approved", title="D2", department="it")
    _move_to(client, r1_headers, a5k_headers, "submitted", title="D3", department="Beta")
    _move_to(client, r1_headers, a5k_headers, "submitted", title="D3b", department="ops")
    _move_to(client, r1_headers, a5k_headers, "ordered", title="D4", department="Alpha")
    arch_dept_id, _ = _move_to(
        client, r1_headers, a5k_headers, "submitted", title="D5", department="Legal"
    )
    assert client.post(f"/requisitions/{arch_dept_id}/archive", headers=a5k_headers).status_code == 200

    # Directly set outer spaces on D2 to verify SQL trim(department) grouping
    db_session.get(Requisition, d2_id).department = " it "
    db_session.commit()

    # Weekly receipt boundary timestamps (direct DB updates needed for historical UTC boundaries)
    boundary_specs = [
        # Inside current ISO week: Monday 00:00:00 UTC + archived Thursday UTC
        ("Rec Mon 00:00", datetime(2026, 12, 7, 0, 0, 0, tzinfo=timezone.utc), False),
        ("Rec Archived Current", datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc), True),
        # Sunday 23:59:59 UTC belongs to previous week (2026-11-30)
        ("Rec Sun 23:59:59", datetime(2026, 12, 6, 23, 59, 59, tzinfo=timezone.utc), False),
        # Oldest week start inside 8-week window (2026-10-19)
        ("Rec Oldest Window", datetime(2026, 10, 19, 0, 0, 0, tzinfo=timezone.utc), True),
        # Outside 8-week window (older)
        ("Rec Too Old", datetime(2026, 10, 18, 23, 59, 59, tzinfo=timezone.utc), False),
        # At or after next Monday 00:00:00 UTC -> excluded from current week & 8-week window
        ("Rec Next Mon 00:00", datetime(2026, 12, 14, 0, 0, 0, tzinfo=timezone.utc), False),
    ]
    for title, ts, should_archive in boundary_specs:
        rec_id, rec_lines = _move_to(
            client,
            r1_headers,
            a5k_headers,
            "ordered",
            title=title,
            department="Alpha" if title == "Rec Mon 00:00" else "IT",
        )
        assert (
            client.post(
                f"/requisitions/{rec_id}/lines/{rec_lines[0]}/receipts",
                headers=a5k_headers,
                json={"quantity": 1},
            ).status_code
            == 200
        )
        req_obj = db_session.get(Requisition, rec_id)
        req_obj.received_at = ts
        if should_archive:
            req_obj.archived_at = datetime(2026, 12, 9, tzinfo=timezone.utc)
    db_session.commit()

    dash = client.get("/dashboard", headers=a5k_headers).json()

    # Check by_department (count DESC, then case-insensitive label ASC: Beta before ops;
    # "IT" and " it " share one trimmed group with label min(trim(department)))
    assert len(dash["by_department"]) == 4
    assert dash["by_department"][0]["count"] == 5
    assert dash["by_department"][0]["department"] in {"IT", "it"}
    assert dash["by_department"][1:] == [
        {"department": "Alpha", "count": 2},
        {"department": "Beta", "count": 1},
        {"department": "ops", "count": 1},
    ]

    # Check by_status excludes archived rows and preserves lifecycle order
    assert dash["by_status"] == [
        {"status": "draft", "count": 0},
        {"status": "submitted", "count": 3},
        {"status": "approved", "count": 1},
        {"status": "ordered", "count": 1},
        {"status": "received", "count": 4},
    ]

    # Check received_per_week (8 Mondays oldest first, exact boundary buckets)
    weeks = dash["received_per_week"]
    assert len(weeks) == 8
    assert all(date.fromisoformat(w["week_start"]).weekday() == 0 for w in weeks)
    assert weeks == [
        {"week_start": "2026-10-19", "count": 1},
        {"week_start": "2026-10-26", "count": 0},
        {"week_start": "2026-11-02", "count": 0},
        {"week_start": "2026-11-09", "count": 0},
        {"week_start": "2026-11-16", "count": 0},
        {"week_start": "2026-11-23", "count": 0},
        {"week_start": "2026-11-30", "count": 1},
        {"week_start": "2026-12-07", "count": 2},
    ]
    assert weeks[-1]["week_start"] == "2026-12-07"
    assert dash["headline"]["received_this_week"] == weeks[-1]["count"] == 2


def test_dashboard_fixed_query_count_between_1_and_10_requisitions(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1_headers = login_headers(users["requester1"].email)
    a5k = users["approver_5k"]
    a5k_headers = login_headers(a5k.email)
    engine = db_session.get_bind()

    _move_to(
        client,
        r1_headers,
        a5k_headers,
        "ordered",
        title="Query Count 0",
        department="Ops",
        needed_by="2026-12-05",
    )

    def _measure_service_queries() -> int:
        _ = (a5k.id, a5k.role)
        statements: list[str] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", _before)
        try:
            dashboard_service.get_dashboard(db_session, a5k)
        finally:
            event.remove(engine, "before_cursor_execute", _before)
        return len(statements)

    count_1 = _measure_service_queries()
    assert count_1 == 5

    r1_id = users["requester1"].id
    extra = [
        Requisition(
            owner_id=r1_id,
            title=f"Bulk {i}",
            vendor_name="Vendor",
            department=f"Dept {i % 3}",
            needed_by=date(2026, 12, 1 + (i % 6)),
            status=("submitted", "approved", "ordered", "received")[i % 4],
            received_at=(
                datetime(2026, 12, 8, tzinfo=timezone.utc) if i % 4 == 3 else None
            ),
        )
        for i in range(9)
    ]
    db_session.add_all(extra)
    db_session.commit()

    count_10 = _measure_service_queries()
    assert count_10 == count_1 == 5
