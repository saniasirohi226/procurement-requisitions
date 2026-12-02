from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import quote

from sqlalchemy import event

from app.models import LineItem, Requisition, RequisitionApprover
from app.services import overdue as overdue_service
from app.services import requisitions as req_service
from tests.conftest import TEST_ENGINE


def _seed_requisition(
    db_session,
    *,
    owner_id: int,
    title: str,
    vendor_name: str = "Standard Vendor",
    department: str = "Operations",
    needed_by: date = date(2026, 12, 20),
    status: str = "submitted",
    archived_at: datetime | None = None,
    received_at: datetime | None = None,
    created_at: datetime | None = None,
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
    if created_at is not None:
        req.created_at = created_at
        req.updated_at = created_at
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


def test_search_q_title_vendor_case_empty_and_escaped_wildcards(
    client, db_session, users, login_headers
):
    r1_id = users["requester1"].id
    a5k_headers = login_headers(users["approver_5k"].email)

    title_match = _seed_requisition(
        db_session, owner_id=r1_id, title="Alpha Laptop Pro", vendor_name="Acme"
    )
    vendor_match = _seed_requisition(
        db_session, owner_id=r1_id, title="Desk Chairs", vendor_name="Beta Laptop Supply"
    )
    pct_match = _seed_requisition(
        db_session, owner_id=r1_id, title="100% Cotton Towels", vendor_name="Linen Co"
    )
    _seed_requisition(
        db_session, owner_id=r1_id, title="1000 Cotton Towels", vendor_name="Linen Co"
    )
    under_match = _seed_requisition(
        db_session, owner_id=r1_id, title="Item_A Kit", vendor_name="Part_B Tools"
    )
    _seed_requisition(
        db_session, owner_id=r1_id, title="ItemXA Kit", vendor_name="PartXB Tools"
    )
    slash_match = _seed_requisition(
        db_session, owner_id=r1_id, title=r"Path\Slash Item", vendor_name="Plain"
    )
    _seed_requisition(
        db_session, owner_id=r1_id, title="PathSlash Item", vendor_name="Plain"
    )
    db_session.commit()

    # Case-insensitive & trimmed search across title OR vendor_name
    resp = client.get(f"/requisitions?q={quote('  LaPtOp  ')}", headers=a5k_headers)
    assert resp.status_code == 200
    assert {item["id"] for item in resp.json()["items"]} == {title_match.id, vendor_match.id}

    # Empty / whitespace q is ignored
    for empty_q in ("", "   "):
        all_resp = client.get(f"/requisitions?q={quote(empty_q)}", headers=a5k_headers)
        assert all_resp.status_code == 200
        assert all_resp.json()["total"] == 8

    # Literal %, _, and \ escaping
    pct_resp = client.get(f"/requisitions?q={quote('100%')}", headers=a5k_headers)
    assert [item["id"] for item in pct_resp.json()["items"]] == [pct_match.id]

    under_title_resp = client.get("/requisitions?q=item_a", headers=a5k_headers)
    assert [item["id"] for item in under_title_resp.json()["items"]] == [under_match.id]

    under_vendor_resp = client.get("/requisitions?q=PART_B", headers=a5k_headers)
    assert [item["id"] for item in under_vendor_resp.json()["items"]] == [under_match.id]

    slash_resp = client.get(f"/requisitions?q={quote(r'Path\Slash')}", headers=a5k_headers)
    assert [item["id"] for item in slash_resp.json()["items"]] == [slash_match.id]


def test_filters_combinations_visibility_queue_and_include_archived(
    client, db_session, users, login_headers, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1 = users["requester1"]
    r2 = users["requester2"]
    a5k = users["approver_5k"]
    a50k = users["approver_50k"]

    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    r1_draft = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="R1 Draft",
        department="Operations",
        status="draft",
    )
    r2_draft = _seed_requisition(
        db_session,
        owner_id=r2.id,
        title="R2 Draft",
        department="Operations",
        status="draft",
    )
    sub_r1_mine = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="R1 Sub Mine",
        vendor_name="Northwind",
        department="Engineering",
        status="submitted",
        approver_ids=[a5k.id],
    )
    sub_r2_other = _seed_requisition(
        db_session,
        owner_id=r2.id,
        title="R2 Sub Other",
        department="Engineering West",
        status="submitted",
        approver_ids=[a50k.id],
    )
    sub_r1_unassigned = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="R1 Sub Unassigned",
        department="Operations",
        status="submitted",
    )
    ordered_overdue = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Ordered Overdue",
        department="Engineering",
        needed_by=date(2026, 12, 9),
        status="ordered",
        lines=[("Sensor", 3, Decimal("10.00"), 1)],
    )
    ordered_due_today = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Ordered Due Today",
        department="Engineering",
        needed_by=date(2026, 12, 10),
        status="ordered",
        lines=[("Cable", 2, Decimal("5.00"), 0)],
    )
    received_past = _seed_requisition(
        db_session,
        owner_id=r2.id,
        title="Received Past",
        department="Engineering",
        needed_by=date(2026, 12, 1),
        status="received",
        received_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
        lines=[("Bolt", 4, Decimal("2.50"), 4)],
    )
    archived_sub_mine = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="Archived Sub Mine",
        vendor_name="Northwind",
        department="Engineering",
        status="submitted",
        archived_at=datetime(2026, 12, 5, tzinfo=timezone.utc),
        approver_ids=[a5k.id],
    )
    db_session.commit()

    # Single filters
    assert [
        item["id"]
        for item in client.get("/requisitions?status=received", headers=a5k_headers).json()["items"]
    ] == [received_past.id]

    eng_ids = {
        item["id"]
        for item in client.get("/requisitions?department=engineering", headers=a5k_headers).json()["items"]
    }
    assert eng_ids == {sub_r1_mine.id, ordered_overdue.id, ordered_due_today.id, received_past.id}
    assert sub_r2_other.id not in eng_ids  # exact match excludes "Engineering West"

    r2_visible_ids = {
        item["id"]
        for item in client.get(f"/requisitions?owner_id={r2.id}", headers=a5k_headers).json()["items"]
    }
    assert r2_visible_ids == {sub_r2_other.id, received_past.id}

    overdue_true = client.get("/requisitions?overdue=true", headers=a5k_headers).json()
    assert [item["id"] for item in overdue_true["items"]] == [ordered_overdue.id]

    overdue_false = client.get("/requisitions?overdue=false", headers=a5k_headers).json()
    assert {item["id"] for item in overdue_false["items"]} == {
        sub_r1_mine.id,
        sub_r2_other.id,
        sub_r1_unassigned.id,
        ordered_due_today.id,
        received_past.id,
    }

    # Combined filters
    combo = client.get(
        f"/requisitions?status=ordered&department=ENGINEERING&owner_id={r1.id}&overdue=false",
        headers=a5k_headers,
    ).json()
    assert [item["id"] for item in combo["items"]] == [ordered_due_today.id]

    # Visibility always applies first
    assert client.get("/requisitions?status=draft", headers=a5k_headers).json()["total"] == 0
    assert (
        client.get(f"/requisitions?owner_id={r2.id}", headers=r1_headers).json()["total"] == 0
    )
    r1_drafts = client.get("/requisitions?status=draft", headers=r1_headers).json()
    assert [item["id"] for item in r1_drafts["items"]] == [r1_draft.id]
    assert r2_draft.id not in [item["id"] for item in r1_drafts["items"]]

    # assigned_to_me + submitted queue preserved & combinable with new filters
    assert client.get("/requisitions?assigned_to_me=true", headers=r1_headers).status_code == 403
    assert (
        client.get("/requisitions?assigned_to_me=true&status=ordered", headers=a5k_headers).status_code
        == 422
    )
    queue_default = client.get("/requisitions?assigned_to_me=true", headers=a5k_headers).json()
    assert [item["id"] for item in queue_default["items"]] == [sub_r1_mine.id]

    queue_combo = client.get(
        f"/requisitions?status=submitted&assigned_to_me=true&q=northwind&department=engineering&owner_id={r1.id}",
        headers=a5k_headers,
    ).json()
    assert [item["id"] for item in queue_combo["items"]] == [sub_r1_mine.id]

    assert (
        client.get(
            f"/requisitions?assigned_to_me=true&owner_id={r2.id}", headers=a5k_headers
        ).json()["total"]
        == 0
    )

    # include_archived works alongside new filters and queue
    arch_filtered = client.get(
        "/requisitions?include_archived=true&status=submitted&department=Engineering&q=northwind",
        headers=a5k_headers,
    ).json()
    assert {item["id"] for item in arch_filtered["items"]} == {
        sub_r1_mine.id,
        archived_sub_mine.id,
    }

    arch_queue = client.get(
        "/requisitions?include_archived=true&assigned_to_me=true",
        headers=a5k_headers,
    ).json()
    assert {item["id"] for item in arch_queue["items"]} == {
        sub_r1_mine.id,
        archived_sub_mine.id,
    }


def test_sorting_pagination_and_validation_errors(client, db_session, users, login_headers):
    r1 = users["requester1"]
    r1_headers = login_headers(r1.email)
    base_time = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    # Seed 6 requisitions covering all 5 statuses, Decimal totals, and tied needed_by/status/total
    req_draft_zero = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S1 Draft 0",
        status="draft",
        needed_by=date(2026, 12, 20),
        created_at=base_time + timedelta(minutes=1),
    )
    req_sub_small = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S2 Sub 9.99",
        status="submitted",
        needed_by=date(2026, 12, 10),
        created_at=base_time + timedelta(minutes=2),
        lines=[("Item", 1, Decimal("9.99"), 0)],
    )
    req_sub_ten_a = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S3 Sub 10.00 A",
        status="submitted",
        needed_by=date(2026, 12, 10),
        created_at=base_time + timedelta(minutes=3),
        lines=[("Item", 1, Decimal("10.00"), 0)],
    )
    req_approved_ten_b = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S4 App 10.00 B",
        status="approved",
        needed_by=date(2026, 12, 15),
        created_at=base_time + timedelta(minutes=4),
        lines=[("Item", 2, Decimal("5.00"), 0)],
    )
    req_ordered_mid = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S5 Ord 99.95",
        status="ordered",
        needed_by=date(2026, 12, 18),
        created_at=base_time + timedelta(minutes=5),
        lines=[("Item", 1, Decimal("99.95"), 0)],
    )
    req_received_big = _seed_requisition(
        db_session,
        owner_id=r1.id,
        title="S6 Rec 100.05",
        status="received",
        needed_by=date(2026, 12, 12),
        created_at=base_time + timedelta(minutes=6),
        lines=[("Item", 1, Decimal("100.05"), 1)],
    )
    db_session.commit()

    # Default sort is created_at desc (with id desc tie-breaker)
    default_ids = [
        item["id"] for item in client.get("/requisitions", headers=r1_headers).json()["items"]
    ]
    assert default_ids == [
        req_received_big.id,
        req_ordered_mid.id,
        req_approved_ten_b.id,
        req_sub_ten_a.id,
        req_sub_small.id,
        req_draft_zero.id,
    ]

    # Sort by needed_by asc & desc (ties on 2026-12-10 break by id in same direction)
    nb_asc = [
        item["id"]
        for item in client.get("/requisitions?sort=needed_by&order=asc", headers=r1_headers).json()[
            "items"
        ]
    ]
    assert nb_asc == [
        req_sub_small.id,
        req_sub_ten_a.id,
        req_received_big.id,
        req_approved_ten_b.id,
        req_ordered_mid.id,
        req_draft_zero.id,
    ]
    nb_desc = [
        item["id"]
        for item in client.get("/requisitions?sort=needed_by&order=desc", headers=r1_headers).json()[
            "items"
        ]
    ]
    assert nb_desc == list(reversed(nb_asc))

    # Sort by total exact Decimal order (0.00 < 9.99 < 10.00 (a < b) < 99.95 < 100.05)
    tot_asc = [
        item["id"]
        for item in client.get("/requisitions?sort=total&order=asc", headers=r1_headers).json()[
            "items"
        ]
    ]
    assert tot_asc == [
        req_draft_zero.id,
        req_sub_small.id,
        req_sub_ten_a.id,
        req_approved_ten_b.id,
        req_ordered_mid.id,
        req_received_big.id,
    ]
    tot_desc = [
        item["id"]
        for item in client.get("/requisitions?sort=total&order=desc", headers=r1_headers).json()[
            "items"
        ]
    ]
    assert tot_desc == list(reversed(tot_asc))

    # Sort by status lifecycle order + stable tie-break across page boundary
    st_p1 = client.get(
        "/requisitions?sort=status&order=asc&page=1&page_size=2", headers=r1_headers
    ).json()
    st_p2 = client.get(
        "/requisitions?sort=status&order=asc&page=2&page_size=2", headers=r1_headers
    ).json()
    st_p3 = client.get(
        "/requisitions?sort=status&order=asc&page=3&page_size=2", headers=r1_headers
    ).json()
    assert st_p1["total"] == 6 and len(st_p1["items"]) == 2
    assert [i["id"] for i in st_p1["items"] + st_p2["items"] + st_p3["items"]] == [
        req_draft_zero.id,
        req_sub_small.id,
        req_sub_ten_a.id,
        req_approved_ten_b.id,
        req_ordered_mid.id,
        req_received_big.id,
    ]

    st_desc_p1 = client.get(
        "/requisitions?sort=status&order=desc&page=1&page_size=4", headers=r1_headers
    ).json()
    st_desc_p2 = client.get(
        "/requisitions?sort=status&order=desc&page=2&page_size=4", headers=r1_headers
    ).json()
    assert st_desc_p1["total"] == 6 and st_desc_p2["total"] == 6
    assert [i["id"] for i in st_desc_p1["items"] + st_desc_p2["items"]] == [
        req_received_big.id,
        req_ordered_mid.id,
        req_approved_ten_b.id,
        req_sub_ten_a.id,
        req_sub_small.id,
        req_draft_zero.id,
    ]

    # Page beyond end returns empty items with exact match total
    past_end = client.get(
        "/requisitions?sort=status&order=asc&page=9&page_size=5", headers=r1_headers
    ).json()
    assert past_end["items"] == []
    assert past_end["total"] == 6
    assert past_end["page"] == 9
    assert past_end["page_size"] == 5

    # Invalid query params -> 422
    for bad_query in (
        "page=0",
        "page_size=101",
        "sort=title",
        "order=up",
        "status=cancelled",
    ):
        assert client.get(f"/requisitions?{bad_query}", headers=r1_headers).status_code == 422


def test_owner_email_on_list_detail_and_users_role_requester(
    client, db_session, users, login_headers
):
    r1 = users["requester1"]
    r2 = users["requester2"]
    a5k = users["approver_5k"]

    r1_headers = login_headers(r1.email)
    a5k_headers = login_headers(a5k.email)

    req1 = _seed_requisition(db_session, owner_id=r1.id, title="R1 Owned", status="submitted")
    req2 = _seed_requisition(db_session, owner_id=r2.id, title="R2 Owned", status="submitted")
    db_session.commit()

    list_items = client.get("/requisitions", headers=a5k_headers).json()["items"]
    emails_by_id = {item["id"]: item["owner_email"] for item in list_items}
    assert emails_by_id == {req1.id: r1.email, req2.id: r2.email}

    d1 = client.get(f"/requisitions/{req1.id}", headers=a5k_headers)
    d2 = client.get(f"/requisitions/{req2.id}", headers=a5k_headers)
    assert d1.status_code == 200 and d1.json()["owner_email"] == r1.email
    assert d2.status_code == 200 and d2.json()["owner_email"] == r2.email

    # Approver can list role=requester; requester gets 403
    assert client.get("/users?role=requester", headers=r1_headers).status_code == 403
    req_users = client.get("/users?role=requester", headers=a5k_headers)
    assert req_users.status_code == 200
    assert {u["email"] for u in req_users.json()} == {r1.email, r2.email}
    assert all(u["role"] == "requester" for u in req_users.json())


def test_list_query_count_bounded_with_filters_and_sorting(
    db_session, users, monkeypatch
):
    fake_today = date(2026, 12, 10)
    monkeypatch.setattr(overdue_service, "current_date", lambda: fake_today)

    r1 = users["requester1"]
    r1_id = r1.id
    a5k = users["approver_5k"]

    _seed_requisition(
        db_session,
        owner_id=r1_id,
        title="Bounded Target 0",
        vendor_name="Acme",
        department="Engineering",
        status="ordered",
        needed_by=date(2026, 12, 15),
        lines=[("Part", 1, Decimal("25.00"), 0)],
    )
    db_session.commit()

    def _run_and_count() -> tuple[int, int]:
        _ = (a5k.id, a5k.role)
        count = 0

        def _before(conn, cursor, statement, parameters, context, executemany):
            nonlocal count
            count += 1

        event.listen(TEST_ENGINE, "before_cursor_execute", _before)
        try:
            resp = req_service.list_requisitions(
                db_session,
                a5k,
                page=1,
                page_size=20,
                q="Bounded Target",
                department="engineering",
                owner_id=r1_id,
                overdue=False,
                sort="total",
                order="desc",
            )
        finally:
            event.remove(TEST_ENGINE, "before_cursor_execute", _before)
        return count, resp.total

    sql_count_1, total_1 = _run_and_count()
    assert total_1 == 1

    for i in range(1, 10):
        _seed_requisition(
            db_session,
            owner_id=r1_id,
            title=f"Bounded Target {i}",
            vendor_name="Acme",
            department="Engineering",
            status="ordered",
            needed_by=date(2026, 12, 15 + i),
            lines=[("Part", i + 1, Decimal("25.00"), 0)],
        )
    db_session.commit()

    sql_count_10, total_10 = _run_and_count()
    assert total_10 == 10
    assert sql_count_10 == sql_count_1
