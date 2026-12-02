from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import LineItem, Receipt, Requisition, RequisitionApprover, User
from ..schemas.requisitions import (
    BulkApproveItemResult,
    BulkApproveResponse,
    BulkApproveSummary,
    NeededByExtendRequest,
    ReceiptCreate,
    RejectRequest,
    RequisitionDetailResponse,
)
from .requisitions import (
    _build_detail_response,
    _compute_requisition_total,
    _visibility_clause,
    get_visible_requisition,
    record_event,
)


class _LifecycleHTTPException(HTTPException):
    """HTTPException carrying an internal machine-readable error_code for batch callers."""

    def __init__(
        self,
        *,
        status_code: int,
        detail: str,
        error_code: str | None = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.error_code = error_code

# Single source of truth for requisition status transitions:
# (current_status, action) -> (new_status, event_type)
TRANSITIONS: dict[tuple[str, str], tuple[str, str]] = {
    ("draft", "submit"): ("submitted", "status_change"),
    ("submitted", "approve"): ("approved", "status_change"),
    ("submitted", "reject"): ("draft", "rejection"),
    ("approved", "order"): ("ordered", "status_change"),
    ("ordered", "complete_receiving"): ("received", "status_change"),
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


def _lock_visible_unarchived_requisition(
    db: Session, requisition_id: int, user: User
) -> Requisition:
    """Verify visibility (404), lock row FOR UPDATE with re-read, and reject archived (409)."""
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

    return req


def _prepare_transition(
    db: Session, requisition_id: int, user: User, action: str
) -> Requisition:
    """Run common checks (visibility, lock, archived) and validate the requested transition."""
    req = _lock_visible_unarchived_requisition(db, requisition_id, user)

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
    now = datetime.now(timezone.utc)

    req.status = new_status
    req.version += 1
    req.updated_at = now
    if new_status == "received" and req.received_at is None:
        req.received_at = now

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


def _check_approver_eligibility(
    db: Session, requisition_id: int, actor: User
) -> None:
    """If specific approvers are assigned, ensure the actor is one of them."""
    assigned_ids = db.scalars(
        select(RequisitionApprover.approver_id).where(
            RequisitionApprover.requisition_id == requisition_id
        )
    ).all()
    if assigned_ids and actor.id not in assigned_ids:
        raise _LifecycleHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This requisition is assigned to other approvers; you are not eligible to decide on it.",
            error_code="not_eligible",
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


def approve_requisition(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Approve a submitted requisition if the approver is eligible and within limit."""
    req = _prepare_transition(db, requisition_id, user, "approve")
    _check_approver_eligibility(db, req.id, user)

    if user.approval_limit is None:
        raise _LifecycleHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account does not have an approval limit set.",
            error_code="exceeds_limit",
        )

    total = _compute_requisition_total(db, req.id)
    limit = Decimal(user.approval_limit).quantize(Decimal("0.01"))
    if total > limit:
        higher_approvers = db.scalars(
            select(User)
            .where(
                User.role == "approver",
                User.approval_limit.is_not(None),
                User.approval_limit >= total,
            )
            .order_by(User.approval_limit.asc(), User.email.asc())
        ).all()
        if higher_approvers:
            candidates = ", ".join(
                f"{approver.email} ({Decimal(approver.approval_limit).quantize(Decimal('0.01'))})"
                for approver in higher_approvers
            )
            detail = (
                f"Total {total} exceeds your approval limit of {limit}. "
                f"An approver with a higher limit is needed: {candidates}."
            )
        else:
            detail = (
                f"Total {total} exceeds your approval limit of {limit}. "
                "No approver currently has a high enough limit."
            )
        raise _LifecycleHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
            error_code="exceeds_limit",
        )

    _apply_transition(db, req, user, "approve")
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def _get_visible_title(db: Session, requisition_id: int, user: User) -> str | None:
    """Read title only if visible to the user, then reset any read transaction."""
    try:
        return db.scalar(
            select(Requisition.title).where(
                Requisition.id == requisition_id,
                _visibility_clause(user),
            )
        )
    except Exception:
        return None
    finally:
        db.rollback()


def bulk_approve_requisitions(
    db: Session, ids: list[int], user: User
) -> BulkApproveResponse:
    """Approve submitted requisitions independently in request order via approve_requisition."""
    unique_ids = list(dict.fromkeys(ids))
    results: list[BulkApproveItemResult] = []
    approved_count = 0

    for req_id in unique_ids:
        try:
            detail_resp = approve_requisition(db, req_id, user)
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == status.HTTP_404_NOT_FOUND:
                outcome = "not_found"
                title = None
            elif exc.status_code == status.HTTP_409_CONFLICT:
                outcome = "invalid_state"
                title = _get_visible_title(db, req_id, user)
            elif exc.status_code == status.HTTP_403_FORBIDDEN:
                error_code = getattr(exc, "error_code", None)
                if error_code == "exceeds_limit":
                    outcome = "exceeds_limit"
                elif error_code == "not_eligible":
                    outcome = "not_eligible"
                else:
                    outcome = "error"
                title = _get_visible_title(db, req_id, user)
            else:
                outcome = "error"
                title = _get_visible_title(db, req_id, user)

            results.append(
                BulkApproveItemResult(
                    id=req_id,
                    title=title,
                    outcome=outcome,
                    message=str(exc.detail),
                )
            )
        except Exception:
            db.rollback()
            results.append(
                BulkApproveItemResult(
                    id=req_id,
                    title=_get_visible_title(db, req_id, user),
                    outcome="error",
                    message="Could not be processed; nothing was changed for this requisition",
                )
            )
        else:
            approved_count += 1
            results.append(
                BulkApproveItemResult(
                    id=req_id,
                    title=detail_resp.title,
                    outcome="approved",
                    message="Approved",
                )
            )

    requested = len(unique_ids)
    return BulkApproveResponse(
        results=results,
        summary=BulkApproveSummary(
            requested=requested,
            approved=approved_count,
            refused=requested - approved_count,
        ),
    )


def reject_requisition(
    db: Session, requisition_id: int, data: RejectRequest, user: User
) -> RequisitionDetailResponse:
    """Reject a submitted requisition back to draft with a non-blank reason."""
    req = _prepare_transition(db, requisition_id, user, "reject")
    _check_approver_eligibility(db, req.id, user)

    _apply_transition(db, req, user, "reject", reason=data.reason)
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def order_requisition(
    db: Session, requisition_id: int, user: User
) -> RequisitionDetailResponse:
    """Mark an approved requisition as ordered (any approver, no limit/eligibility restriction)."""
    req = _prepare_transition(db, requisition_id, user, "order")

    _apply_transition(db, req, user, "order")
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def record_receipt(
    db: Session,
    requisition_id: int,
    line_id: int,
    data: ReceiptCreate,
    user: User,
) -> RequisitionDetailResponse:
    """Record goods received on an ordered requisition line and auto-complete when all lines are full."""
    req = _lock_visible_unarchived_requisition(db, requisition_id, user)

    if req.status != "ordered":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Goods can only be received against an Ordered requisition; this one is {req.status.capitalize()}.",
        )

    line = db.scalar(
        select(LineItem)
        .where(
            LineItem.id == line_id,
            LineItem.requisition_id == req.id,
        )
        .execution_options(populate_existing=True)
    )
    if line is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Line item not found",
        )

    remaining = line.ordered_qty - line.received_qty
    if data.quantity > remaining:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot receive {data.quantity}; only {remaining} remaining on this line.",
        )

    old_received_qty = line.received_qty
    new_received_qty = old_received_qty + data.quantity

    receipt = Receipt(
        line_item_id=line.id,
        quantity=data.quantity,
        recorded_by=user.id,
    )
    db.add(receipt)
    line.received_qty = new_received_qty
    req.updated_at = datetime.now(timezone.utc)

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="receipt",
        entity_type="line_item",
        changes={
            "line_item_id": line.id,
            "quantity": data.quantity,
            "received_qty": {
                "old": old_received_qty,
                "new": new_received_qty,
            },
        },
    )

    # Flush updates before the SQL completeness query since autoflush=False.
    db.flush()

    incomplete_line_id = db.scalar(
        select(LineItem.id)
        .where(
            LineItem.requisition_id == req.id,
            LineItem.received_qty != LineItem.ordered_qty,
        )
        .limit(1)
    )
    if incomplete_line_id is None:
        _apply_transition(db, req, user, "complete_receiving")

    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)


def extend_needed_by(
    db: Session,
    requisition_id: int,
    data: NeededByExtendRequest,
    user: User,
) -> RequisitionDetailResponse:
    """Extend an ordered requisition's needed_by date to a strictly later date."""
    req = _lock_visible_unarchived_requisition(db, requisition_id, user)

    if req.status != "ordered":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The needed-by date can only be extended while the requisition is Ordered.",
        )

    if data.needed_by <= req.needed_by:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"New needed_by date must be later than the current needed_by date "
                f"({req.needed_by.isoformat()})."
            ),
        )

    old_needed_by = req.needed_by
    req.needed_by = data.needed_by
    req.updated_at = datetime.now(timezone.utc)

    record_event(
        db,
        requisition_id=req.id,
        actor_id=user.id,
        event_type="needed_by_extended",
        entity_type="requisition",
        changes={
            "needed_by": {
                "old": old_needed_by.isoformat(),
                "new": data.needed_by.isoformat(),
            }
        },
    )
    db.commit()
    db.refresh(req)
    return _build_detail_response(db, req)
