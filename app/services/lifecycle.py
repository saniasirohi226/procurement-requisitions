from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import LineItem, Requisition, User
from ..schemas.requisitions import RequisitionDetailResponse
from .requisitions import (
    _build_detail_response,
    get_visible_requisition,
    record_event,
)

# Single source of truth for requisition status transitions:
# (current_status, action) -> (new_status, event_type)
TRANSITIONS: dict[tuple[str, str], tuple[str, str]] = {
    ("draft", "submit"): ("submitted", "status_change"),
    ("submitted", "approve"): ("approved", "status_change"),
    ("submitted", "reject"): ("draft", "rejection"),
    ("approved", "order"): ("ordered", "status_change"),
}

_ACTION_LABELS: dict[str, tuple[str, str]] = {
    "submit": ("submit", "submitted"),
    "approve": ("approve", "approved"),
    "reject": ("reject", "rejected"),
    "order": ("order", "ordered"),
}


def _invalid_transition_message(current_status: str, action: str) -> str:
    verb, past = _ACTION_LABELS[action]
    allowed_from = [
        from_status.capitalize()
        for (from_status, act) in TRANSITIONS
        if act == action
    ]
    allowed_str = "/".join(allowed_from)
    return (
        f"Cannot {verb} a requisition that is {current_status.capitalize()}. "
        f"Only {allowed_str} requisitions can be {past}."
    )


def _prepare_transition(
    db: Session, requisition_id: int, user: User, action: str
) -> Requisition:
    """Run visibility check, acquire a row lock, re-read, and verify archived/transition state."""
    get_visible_requisition(db, requisition_id, user)

    req = db.scalar(
        select(Requisition)
        .where(Requisition.id == requisition_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requisition not found",
        )

    if req.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This requisition is archived. Restore it before doing anything else.",
        )

    if (req.status, action) not in TRANSITIONS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_invalid_transition_message(req.status, action),
        )

    return req


def _apply_transition(
    db: Session,
    req: Requisition,
    actor: User,
    action: str,
    *,
    reason: str | None = None,
) -> None:
    """Apply a validated status transition, bump version/timestamp, and stage the audit event."""
    new_status, event_type = TRANSITIONS[(req.status, action)]
    old_status = req.status

    req.status = new_status
    req.version += 1
    req.updated_at = datetime.now(timezone.utc)

    record_event(
        db,
        requisition_id=req.id,
        actor_id=actor.id,
        event_type=event_type,
        entity_type="requisition",
        old_status=old_status,
        new_status=new_status,
        reason=reason,
    )


def submit_requisition(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Submit a draft requisition with at least one line item for approval."""
    req = _prepare_transition(db, requisition_id, user, "submit")

    has_line = db.scalar(
        select(LineItem.id).where(LineItem.requisition_id == req.id).limit(1)
    )
    if has_line is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Add at least one line item before submitting.",
        )

    _apply_transition(db, req, user, "submit")
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)
