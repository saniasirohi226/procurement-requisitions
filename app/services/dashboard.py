from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from ..models import Requisition, User
from ..schemas.dashboard import (
    DashboardDepartmentCountResponse,
    DashboardHeadlineResponse,
    DashboardResponse,
    DashboardStatusCountResponse,
    DashboardWeeklyReceivedResponse,
)
from . import overdue as overdue_service
from .requisitions import _build_totals_subquery, _visibility_clause

LIFECYCLE_STATUSES = ("draft", "submitted", "approved", "ordered", "received")


def get_dashboard(db: Session, user: User) -> DashboardResponse:
    """Compute visibility-scoped procurement dashboard metrics via SQL aggregates."""
    today = overdue_service.current_date()
    visibility = _visibility_clause(user)

    # 1. Status counts (non-archived) also provide awaiting_approval
    status_rows = db.execute(
        select(Requisition.status, func.count(Requisition.id))
        .where(visibility, Requisition.archived_at.is_(None))
        .group_by(Requisition.status)
    ).all()
    status_counts = {row_status: int(cnt) for row_status, cnt in status_rows}
    awaiting_approval = status_counts.get("submitted", 0)
    by_status = [
        DashboardStatusCountResponse(status=st, count=status_counts.get(st, 0))
        for st in LIFECYCLE_STATUSES
    ]

    # 2. Open commitments total across visible ordered requisitions (including archived)
    totals_subq = _build_totals_subquery()
    open_commitments_raw = db.scalar(
        select(
            func.coalesce(
                func.sum(func.coalesce(totals_subq.c.total, Decimal("0.00"))),
                Decimal("0.00"),
            )
        )
        .select_from(Requisition)
        .outerjoin(totals_subq, Requisition.id == totals_subq.c.requisition_id)
        .where(visibility, Requisition.status == "ordered")
    )
    open_commitments_value = Decimal(
        open_commitments_raw if open_commitments_raw is not None else Decimal("0.00")
    ).quantize(Decimal("0.01"))

    # 3. Overdue active requisitions (ignores alert dismissals)
    overdue_count = (
        db.scalar(
            select(func.count(Requisition.id)).where(
                visibility,
                Requisition.status == "ordered",
                overdue_service.overdue_sql_expr(today),
                Requisition.archived_at.is_(None),
            )
        )
        or 0
    )

    # 4. Department breakdown (non-archived, grouped case-insensitively and trimmed)
    dept_label_expr = func.min(func.trim(Requisition.department)).label("department")
    dept_count_expr = func.count(Requisition.id).label("count")
    dept_rows = db.execute(
        select(dept_label_expr, dept_count_expr)
        .where(visibility, Requisition.archived_at.is_(None))
        .group_by(func.lower(func.trim(Requisition.department)))
        .order_by(
            dept_count_expr.desc(),
            func.lower(dept_label_expr).asc(),
        )
    ).all()
    by_department = [
        DashboardDepartmentCountResponse(department=dept, count=int(cnt))
        for dept, cnt in dept_rows
    ]

    # 5. Weekly receipts for 8 ISO weeks ending with current week (includes archived)
    current_week_start = today - timedelta(days=today.weekday())
    window_start = current_week_start - timedelta(weeks=7)
    next_week_start = current_week_start + timedelta(days=7)

    window_start_dt = datetime(
        window_start.year, window_start.month, window_start.day, tzinfo=timezone.utc
    )
    window_end_dt = datetime(
        next_week_start.year,
        next_week_start.month,
        next_week_start.day,
        tzinfo=timezone.utc,
    )

    week_start_expr = cast(
        func.date_trunc("week", Requisition.received_at.op("AT TIME ZONE")("UTC")),
        Date,
    )
    week_rows = db.execute(
        select(week_start_expr.label("week_start"), func.count(Requisition.id))
        .where(
            visibility,
            Requisition.received_at.is_not(None),
            Requisition.received_at >= window_start_dt,
            Requisition.received_at < window_end_dt,
        )
        .group_by(week_start_expr)
    ).all()
    week_counts = {week_date: int(cnt) for week_date, cnt in week_rows}

    received_per_week = [
        DashboardWeeklyReceivedResponse(
            week_start=window_start + timedelta(weeks=offset),
            count=week_counts.get(window_start + timedelta(weeks=offset), 0),
        )
        for offset in range(8)
    ]
    received_this_week = week_counts.get(current_week_start, 0)

    return DashboardResponse(
        as_of=today,
        headline=DashboardHeadlineResponse(
            awaiting_approval=awaiting_approval,
            open_commitments_value=open_commitments_value,
            overdue=int(overdue_count),
            received_this_week=received_this_week,
        ),
        by_status=by_status,
        by_department=by_department,
        received_per_week=received_per_week,
    )
