from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..models import LineItem, Requisition, RequisitionApprover, RequisitionEvent, User
from ..schemas.requisitions import (
    AssignedApproverResponse,
    CommentCreate,
    LineItemCreate,
    LineItemResponse,
    LineItemUpdate,
    RequisitionCreate,
    RequisitionDetailResponse,
    RequisitionListResponse,
    RequisitionSummaryResponse,
    RequisitionTimelineEntryResponse,
    RequisitionTimelineResponse,
    RequisitionUpdate,
)
from .overdue import is_requisition_overdue, overdue_sql_expr

_STATUS_ORDER: dict[str, int] = {
    "draft": 1,
    "submitted": 2,
    "approved": 3,
    "ordered": 4,
    "received": 5,
}
_VALID_ORDERS = {"asc", "desc"}


def _serialize_audit_value(value: Any) -> Any:
    """Convert Python values into JSON-safe audit representations (no floats)."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return f"{value.quantize(Decimal('0.01'))}"
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _requisition_snapshot(req: Requisition) -> dict[str, Any]:
    """Build a JSON-safe snapshot of a requisition for creation events."""
    return {
        "id": req.id,
        "owner_id": req.owner_id,
        "title": req.title,
        "vendor_name": req.vendor_name,
        "department": req.department,
        "needed_by": req.needed_by.isoformat(),
        "status": req.status,
        "version": req.version,
    }


def _line_item_snapshot(item: LineItem) -> dict[str, Any]:
    """Build a JSON-safe snapshot of a line item for create/delete events."""
    return {
        "id": item.id,
        "requisition_id": item.requisition_id,
        "description": item.description,
        "ordered_qty": item.ordered_qty,
        "unit_price": _serialize_audit_value(Decimal(item.unit_price)),
        "received_qty": item.received_qty,
    }


def record_event(
    db: Session,
    *,
    requisition_id: int,
    actor_id: int,
    event_type: str,
    entity_type: str,
    old_status: str | None = None,
    new_status: str | None = None,
    reason: str | None = None,
    changes: dict[str, Any] | None = None,
) -> RequisitionEvent:
    """Add an audit event to the session without committing so caller owns the transaction."""
    event = RequisitionEvent(
        requisition_id=requisition_id,
        actor_id=actor_id,
        event_type=event_type,
        entity_type=entity_type,
        old_status=old_status,
        new_status=new_status,
        reason=reason,
        changes=changes,
    )
    db.add(event)
    return event


def _visibility_clause(user: User):
    """Shared SQL filter: requesters see own; approvers see everything except others' drafts."""
    if user.role == "requester":
        return Requisition.owner_id == user.id
    return or_(Requisition.status != "draft", Requisition.owner_id == user.id)


def get_visible_requisition(
    db: Session, requisition_id: int, user: User
) -> Requisition:
    """Fetch a requisition if it exists and is visible to the user; 404 otherwise."""
    req = db.scalar(
        select(Requisition)
        .options(joinedload(Requisition.owner))
        .where(
            Requisition.id == requisition_id,
            _visibility_clause(user),
        )
    )
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found",
        )
    return req


def _require_draft_owner(req: Requisition, user: User) -> None:
    """Ensure the user owns the requisition and it is in editable draft state."""
    if req.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found",
        )
    if req.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft requisitions can be edited",
        )
    if req.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived requisitions cannot be edited",
        )


def _compute_requisition_total(db: Session, requisition_id: int) -> Decimal:
    """Compute requisition total in SQL from its line items."""
    total = db.scalar(
        select(
            func.coalesce(
                func.sum(LineItem.ordered_qty * LineItem.unit_price),
                Decimal("0.00"),
            )
        ).where(LineItem.requisition_id == requisition_id)
    )
    return Decimal(total).quantize(Decimal("0.01"))


def _build_detail_response(
    db: Session, req: Requisition
) -> RequisitionDetailResponse:
    """Assemble a requisition detail payload with SQL-computed total and line items."""
    total = _compute_requisition_total(db, req.id)
    lines = db.scalars(
        select(LineItem)
        .where(LineItem.requisition_id == req.id)
        .order_by(LineItem.id.asc())
    ).all()
    approver_rows = db.execute(
        select(User.id, User.email)
        .join(RequisitionApprover, RequisitionApprover.approver_id == User.id)
        .where(RequisitionApprover.requisition_id == req.id)
        .order_by(User.id.asc())
    ).all()
    return RequisitionDetailResponse(
        id=req.id,
        owner_id=req.owner_id,
        owner_email=req.owner.email,
        title=req.title,
        vendor_name=req.vendor_name,
        department=req.department,
        needed_by=req.needed_by,
        status=req.status,
        archived_at=req.archived_at,
        received_at=req.received_at,
        version=req.version,
        total=total,
        is_overdue=is_requisition_overdue(req, lines),
        created_at=req.created_at,
        updated_at=req.updated_at,
        line_items=[LineItemResponse.model_validate(line) for line in lines],
        assigned_approvers=[
            AssignedApproverResponse(id=row.id, email=row.email)
            for row in approver_rows
        ],
    )


def create_requisition(
    db: Session, data: RequisitionCreate, user: User
) -> RequisitionDetailResponse:
    """Create a new draft requisition and record its creation event atomically."""
    req = Requisition(
        owner_id=user.id,
        title=data.title,
        vendor_name=data.vendor_name,
        department=data.department,
        needed_by=data.needed_by,
        status="draft",
        version=1,
    )
    db.add(req)
    db.flush()

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="created",
        entity_type="requisition",
        changes=_requisition_snapshot(req),
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def _escape_ilike(value: str) -> str:
    """Escape LIKE/ILIKE wildcards (%, _) and the backslash escape character."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_totals_subquery():
    """Return a grouped SQL subquery of ordered line totals per requisition."""
    return (
        select(
            LineItem.requisition_id.label("requisition_id"),
            func.coalesce(
                func.sum(LineItem.ordered_qty * LineItem.unit_price),
                Decimal("0.00"),
            ).label("total"),
        )
        .group_by(LineItem.requisition_id)
        .subquery()
    )


def list_requisitions(
    db: Session,
    user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    include_archived: bool = False,
    q: str | None = None,
    status_filter: str | None = None,
    department: str | None = None,
    owner_id: int | None = None,
    overdue: bool | None = None,
    sort: str = "created_at",
    order: str = "desc",
    assigned_to_me: bool = False,
) -> RequisitionListResponse:
    """List visible requisitions with SQL filters, sorting, grouped totals, and owner email."""
    if status_filter is not None and status_filter not in _STATUS_ORDER:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid status filter.",
        )

    filters = [_visibility_clause(user)]
    if not include_archived:
        filters.append(Requisition.archived_at.is_(None))

    if assigned_to_me:
        if user.role != "approver":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only approvers can filter by assigned_to_me.",
            )
        if status_filter is not None and status_filter != "submitted":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="assigned_to_me only applies to submitted requisitions and cannot be combined with a different status.",
            )
        filters.append(Requisition.status == "submitted")
        filters.append(
            exists(
                select(1).where(
                    RequisitionApprover.requisition_id == Requisition.id,
                    RequisitionApprover.approver_id == user.id,
                )
            )
        )
    elif status_filter is not None:
        filters.append(Requisition.status == status_filter)

    if q is not None:
        trimmed_q = q.strip()
        if trimmed_q:
            pattern = f"%{_escape_ilike(trimmed_q)}%"
            filters.append(
                or_(
                    Requisition.title.ilike(pattern, escape="\\"),
                    Requisition.vendor_name.ilike(pattern, escape="\\"),
                )
            )

    if department is not None:
        filters.append(func.lower(Requisition.department) == department.lower())

    if owner_id is not None:
        filters.append(Requisition.owner_id == owner_id)

    overdue_expr = overdue_sql_expr()
    if overdue is True:
        filters.append(overdue_expr)
    elif overdue is False:
        filters.append(~overdue_expr)

    totals_subq = _build_totals_subquery()
    total_expr = func.coalesce(totals_subq.c.total, Decimal("0.00"))
    status_order_expr = case(
        *[(Requisition.status == name, rank) for name, rank in _STATUS_ORDER.items()],
        else_=len(_STATUS_ORDER) + 1,
    )
    sort_columns = {
        "needed_by": Requisition.needed_by,
        "total": total_expr,
        "status": status_order_expr,
        "created_at": Requisition.created_at,
    }
    if sort not in sort_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid sort key.",
        )
    if order not in _VALID_ORDERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid sort order.",
        )
    sort_expr = sort_columns[sort]
    order_clauses = (
        (sort_expr.asc(), Requisition.id.asc())
        if order == "asc"
        else (sort_expr.desc(), Requisition.id.desc())
    )

    total_count = db.scalar(select(func.count(Requisition.id)).where(*filters)) or 0

    rows = db.execute(
        select(
            Requisition,
            User.email.label("owner_email"),
            total_expr.label("total"),
            overdue_expr.label("is_overdue"),
        )
        .join(User, Requisition.owner_id == User.id)
        .outerjoin(totals_subq, Requisition.id == totals_subq.c.requisition_id)
        .where(*filters)
        .order_by(*order_clauses)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        RequisitionSummaryResponse(
            id=req.id,
            owner_id=req.owner_id,
            owner_email=owner_email,
            title=req.title,
            vendor_name=req.vendor_name,
            department=req.department,
            needed_by=req.needed_by,
            status=req.status,
            archived_at=req.archived_at,
            received_at=req.received_at,
            version=req.version,
            total=Decimal(total).quantize(Decimal("0.01")),
            is_overdue=bool(is_overdue),
            created_at=req.created_at,
            updated_at=req.updated_at,
        )
        for req, owner_email, total, is_overdue in rows
    ]

    return RequisitionListResponse(
        items=items,
        total=total_count,
        page=page,
        page_size=page_size,
    )


def get_requisition_detail(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Return a visible requisition with its line items and SQL-computed total."""
    req = get_visible_requisition(db, requisition_id, user)
    return _build_detail_response(db, req)


def update_requisition(
    db: Session, requisition_id: int, data: RequisitionUpdate, user: User
) -> RequisitionDetailResponse:
    """Update editable fields on a draft requisition; no-op if nothing actually changed."""
    req = get_visible_requisition(db, requisition_id, user)
    _require_draft_owner(req, user)

    changes: dict[str, dict[str, Any]] = {}
    for field in data.model_fields_set:
        new_val = getattr(data, field)
        old_val = getattr(req, field)
        if new_val != old_val:
            changes[field] = {
                "old": _serialize_audit_value(old_val),
                "new": _serialize_audit_value(new_val),
            }
            setattr(req, field, new_val)

    if changes:
        record_event(
            db,
            requisition_id=req.id,
            actor_id=user.id,
            event_type="updated",
            entity_type="requisition",
            changes=changes,
        )
        db.commit()
        db.refresh(req)

    return _build_detail_response(db, req)


def archive_requisition(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Soft-archive a visible requisition and log an archived event."""
    req = get_visible_requisition(db, requisition_id, user)
    if req.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Requisition is already archived",
        )

    now = datetime.now(timezone.utc)
    req.archived_at = now
    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="archived",
        entity_type="requisition",
        changes={"archived_at": {"old": None, "new": now.isoformat()}},
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def restore_requisition(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Restore an archived requisition and log a restored event."""
    req = get_visible_requisition(db, requisition_id, user)
    if req.archived_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Requisition is not archived",
        )

    old_archived_at = _serialize_audit_value(req.archived_at)
    req.archived_at = None
    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="restored",
        entity_type="requisition",
        changes={"archived_at": {"old": old_archived_at, "new": None}},
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def _get_draft_line_item(
    db: Session, requisition_id: int, line_id: int, user: User
) -> tuple[Requisition, LineItem]:
    """Verify requisition visibility, draft ownership, and line item membership."""
    req = get_visible_requisition(db, requisition_id, user)
    _require_draft_owner(req, user)

    line = db.scalar(
        select(LineItem).where(
            LineItem.id == line_id,
            LineItem.requisition_id == req.id,
        )
    )
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Line item not found",
        )
    return req, line


def add_line_item(
    db: Session, requisition_id: int, data: LineItemCreate, user: User
) -> LineItemResponse:
    """Add a line item to a draft requisition and record its creation snapshot."""
    req = get_visible_requisition(db, requisition_id, user)
    _require_draft_owner(req, user)

    line = LineItem(
        requisition_id=req.id,
        description=data.description,
        ordered_qty=data.ordered_qty,
        unit_price=data.unit_price,
        received_qty=0,
    )
    db.add(line)
    db.flush()

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="created",
        entity_type="line_item",
        changes=_line_item_snapshot(line),
    )
    db.commit()
    db.refresh(line)
    return LineItemResponse.model_validate(line)


def update_line_item(
    db: Session,
    requisition_id: int,
    line_id: int,
    data: LineItemUpdate,
    user: User,
) -> LineItemResponse:
    """Update a line item on a draft requisition; no-op if no field actually changes."""
    req, line = _get_draft_line_item(db, requisition_id, line_id, user)

    changes: dict[str, dict[str, Any]] = {}
    for field in data.model_fields_set:
        new_val = getattr(data, field)
        old_val = getattr(line, field)
        if field == "unit_price":
            old_cmp = Decimal(old_val).quantize(Decimal("0.01"))
            new_cmp = Decimal(new_val).quantize(Decimal("0.01"))
            changed = new_cmp != old_cmp
        else:
            changed = new_val != old_val

        if changed:
            changes[field] = {
                "old": _serialize_audit_value(old_val),
                "new": _serialize_audit_value(new_val),
            }
            setattr(line, field, new_val)

    if changes:
        record_event(
            db,
            requisition_id=req.id,
            actor_id=user.id,
            event_type="updated",
            entity_type="line_item",
            changes=changes,
        )
        db.commit()
        db.refresh(line)

    return LineItemResponse.model_validate(line)


def delete_line_item(
    db: Session, requisition_id: int, line_id: int, user: User
) -> None:
    """Delete a line item from a draft requisition and log its snapshot before removal."""
    req, line = _get_draft_line_item(db, requisition_id, line_id, user)
    snapshot = _line_item_snapshot(line)

    db.delete(line)
    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="deleted",
        entity_type="line_item",
        changes=snapshot,
    )
    db.commit()


def _build_timeline_entry(
    evt: RequisitionEvent, *, actor_email: str, actor_role: str
) -> RequisitionTimelineEntryResponse:
    """Build a timeline entry response from loaded event and actor attributes."""
    return RequisitionTimelineEntryResponse(
        id=evt.id,
        requisition_id=evt.requisition_id,
        actor_id=evt.actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        event_type=evt.event_type,
        entity_type=evt.entity_type,
        old_status=evt.old_status,
        new_status=evt.new_status,
        reason=evt.reason,
        changes=evt.changes,
        created_at=evt.created_at,
    )


def get_requisition_timeline(
    db: Session, requisition_id: int, user: User
) -> RequisitionTimelineResponse:
    """Return chronological audit and comment events for a visible requisition."""
    req = get_visible_requisition(db, requisition_id, user)
    rows = db.execute(
        select(RequisitionEvent, User.email, User.role)
        .join(User, RequisitionEvent.actor_id == User.id)
        .where(RequisitionEvent.requisition_id == req.id)
        .order_by(RequisitionEvent.created_at.asc(), RequisitionEvent.id.asc())
    ).all()

    return RequisitionTimelineResponse(
        items=[
            _build_timeline_entry(evt, actor_email=email, actor_role=role)
            for evt, email, role in rows
        ]
    )


def add_comment(
    db: Session, requisition_id: int, data: CommentCreate, user: User
) -> RequisitionTimelineEntryResponse:
    """Record a comment event on a visible, non-archived requisition."""
    req = get_visible_requisition(db, requisition_id, user)
    if req.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This requisition is archived. Restore it before doing anything else.",
        )

    actor_email = user.email
    actor_role = user.role
    evt = record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="comment",
        entity_type="requisition",
        changes={"body": data.body},
    )
    db.commit()
    db.refresh(evt)
    return _build_timeline_entry(evt, actor_email=actor_email, actor_role=actor_role)
