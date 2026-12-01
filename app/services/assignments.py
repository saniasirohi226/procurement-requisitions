from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import RequisitionApprover, User
from ..schemas.requisitions import RequisitionDetailResponse
from .lifecycle import _lock_visible_unarchived_requisition
from .requisitions import _build_detail_response, record_event


def _get_assigned_approver_ids(db: Session, requisition_id: int) -> list[int]:
    """Return sorted approver user IDs currently assigned to a requisition."""
    return list(
        db.scalars(
            select(RequisitionApprover.approver_id)
            .where(RequisitionApprover.requisition_id == requisition_id)
            .order_by(RequisitionApprover.approver_id.asc())
        ).all()
    )


def assign_approver(
    db: Session,
    requisition_id: int,
    approver_id: int,
    user: User,
) -> RequisitionDetailResponse:
    """Idempotently assign an approver to a visible, non-archived requisition."""
    req = _lock_visible_unarchived_requisition(db, requisition_id, user)

    target = db.get(User, approver_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if target.role != "approver":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Assigned user must have the approver role.",
        )

    old_ids = _get_assigned_approver_ids(db, req.id)
    if target.id in old_ids:
        return _build_detail_response(db, req)

    db.add(RequisitionApprover(requisition_id=req.id, approver_id=target.id))
    req.updated_at = datetime.now(timezone.utc)
    new_ids = sorted([*old_ids, target.id])

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="updated",
        entity_type="requisition",
        changes={
            "action": "assigned",
            "approver_id": target.id,
            "email": target.email,
            "assigned_approver_ids": {
                "old": old_ids,
                "new": new_ids,
            },
        },
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def remove_approver(
    db: Session,
    requisition_id: int,
    approver_id: int,
    user: User,
) -> RequisitionDetailResponse:
    """Idempotently remove an approver assignment from a visible, non-archived requisition."""
    req = _lock_visible_unarchived_requisition(db, requisition_id, user)

    existing = db.scalar(
        select(RequisitionApprover).where(
            RequisitionApprover.requisition_id == req.id,
            RequisitionApprover.approver_id == approver_id,
        )
    )
    if existing is None:
        return _build_detail_response(db, req)

    old_ids = _get_assigned_approver_ids(db, req.id)
    new_ids = [aid for aid in old_ids if aid != approver_id]
    target = db.get(User, approver_id)

    db.delete(existing)
    req.updated_at = datetime.now(timezone.utc)

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="updated",
        entity_type="requisition",
        changes={
            "action": "removed",
            "approver_id": approver_id,
            "email": target.email if target is not None else None,
            "assigned_approver_ids": {
                "old": old_ids,
                "new": new_ids,
            },
        },
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)
