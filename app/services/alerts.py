from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import exists, func, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..models import AlertDismissal, Requisition, RequisitionApprover, User
from ..schemas.alerts import (
    AlertCountResponse,
    AlertDismissResponse,
    AlertItemResponse,
    AlertListResponse,
)
from . import overdue as overdue_service
from .requisitions import (
    _build_totals_subquery,
    _visibility_clause,
    get_visible_requisition,
)


def _active_alert_filters(user: User, today: date) -> list:
    """Shared SQL predicates defining active alerts visible to the user."""
    filters = [
        _visibility_clause(user),
        Requisition.status == "ordered",
        overdue_service.overdue_sql_expr(today),
        Requisition.archived_at.is_(None),
    ]
    if user.role == "approver":
        filters.append(
            ~exists(
                select(AlertDismissal.id).where(
                    AlertDismissal.requisition_id == Requisition.id,
                    AlertDismissal.approver_id == user.id,
                    AlertDismissal.needed_by_snapshot == Requisition.needed_by,
                )
            )
        )
    return filters


def list_alerts(db: Session, user: User) -> AlertListResponse:
    """Return active overdue alerts visible to the user in one SQL query."""
    today = overdue_service.current_date()
    filters = _active_alert_filters(user, today)
    totals_subq = _build_totals_subquery()
    total_expr = func.coalesce(totals_subq.c.total, Decimal("0.00"))

    if user.role == "approver":
        assigned_expr = exists(
            select(RequisitionApprover.approver_id).where(
                RequisitionApprover.requisition_id == Requisition.id,
                RequisitionApprover.approver_id == user.id,
            )
        )
    else:
        assigned_expr = literal(False)

    rows = db.execute(
        select(
            Requisition.id.label("requisition_id"),
            Requisition.title,
            Requisition.vendor_name,
            Requisition.department,
            User.email.label("owner_email"),
            Requisition.needed_by,
            total_expr.label("total"),
            assigned_expr.label("assigned"),
        )
        .join(User, Requisition.owner_id == User.id)
        .outerjoin(totals_subq, Requisition.id == totals_subq.c.requisition_id)
        .where(*filters)
        .order_by(Requisition.needed_by.asc(), Requisition.id.asc())
    ).all()

    items = [
        AlertItemResponse(
            requisition_id=row.requisition_id,
            title=row.title,
            vendor_name=row.vendor_name,
            department=row.department,
            owner_email=row.owner_email,
            needed_by=row.needed_by,
            days_overdue=(today - row.needed_by).days,
            total=Decimal(row.total).quantize(Decimal("0.01")),
            assigned=bool(row.assigned),
            dismissible=bool(row.assigned),
        )
        for row in rows
    ]
    return AlertListResponse(items=items, count=len(items))


def count_alerts(db: Session, user: User) -> AlertCountResponse:
    """Count active overdue alerts visible to the user using the shared alert filter."""
    today = overdue_service.current_date()
    filters = _active_alert_filters(user, today)
    count = db.scalar(select(func.count(Requisition.id)).where(*filters)) or 0
    return AlertCountResponse(count=count)


def dismiss_alert(
    db: Session, requisition_id: int, user: User
) -> AlertDismissResponse:
    """Dismiss an active overdue alert for the assigned approver at the current needed_by date."""
    if user.role != "approver":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires approver role",
        )

    req = get_visible_requisition(db, requisition_id, user)

    is_assigned = db.scalar(
        select(RequisitionApprover.approver_id).where(
            RequisitionApprover.requisition_id == req.id,
            RequisitionApprover.approver_id == user.id,
        )
    )
    if is_assigned is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only approvers assigned to this requisition can dismiss its alert.",
        )

    today = overdue_service.current_date()
    eligible_id = db.scalar(
        select(Requisition.id).where(
            Requisition.id == req.id,
            Requisition.status == "ordered",
            Requisition.archived_at.is_(None),
            overdue_service.overdue_sql_expr(today),
        )
    )
    if eligible_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This requisition is not an active alert.",
        )

    stmt = (
        pg_insert(AlertDismissal)
        .values(
            requisition_id=req.id,
            approver_id=user.id,
            needed_by_snapshot=req.needed_by,
        )
        .on_conflict_do_update(
            constraint="uq_alert_dismissals_requisition_approver",
            set_={
                "needed_by_snapshot": req.needed_by,
                "created_at": func.now(),
            },
        )
    )
    db.execute(stmt)
    db.commit()
    return AlertDismissResponse(requisition_id=req.id, dismissed=True)
