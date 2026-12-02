from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas.requisitions import (
    BulkApproveRequest,
    BulkApproveResponse,
    CommentCreate,
    LineItemCreate,
    LineItemResponse,
    LineItemUpdate,
    NeededByExtendRequest,
    ReceiptCreate,
    RejectRequest,
    RequisitionCreate,
    RequisitionDetailResponse,
    RequisitionListResponse,
    RequisitionTimelineEntryResponse,
    RequisitionTimelineResponse,
    RequisitionUpdate,
)
from ..security import get_current_user, require_approver, require_requester
from ..services import assignments as assignment_service
from ..services import lifecycle as lifecycle_service
from ..services import requisitions as req_service

router = APIRouter(prefix="/requisitions", tags=["requisitions"])


@router.post(
    "",
    response_model=RequisitionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_requisition(
    body: RequisitionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> RequisitionDetailResponse:
    return req_service.create_requisition(db, body, current_user)


@router.get("", response_model=RequisitionListResponse)
def list_requisitions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    include_archived: bool = Query(False),
    q: str | None = Query(None),
    status_filter: Literal[
        "draft", "submitted", "approved", "ordered", "received"
    ] | None = Query(None, alias="status"),
    department: str | None = Query(None),
    owner_id: int | None = Query(None),
    overdue: bool | None = Query(None),
    sort: Literal["needed_by", "total", "status", "created_at"] = Query("created_at"),
    order: Literal["asc", "desc"] = Query("desc"),
    assigned_to_me: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RequisitionListResponse:
    return req_service.list_requisitions(
        db,
        current_user,
        page=page,
        page_size=page_size,
        include_archived=include_archived,
        q=q,
        status_filter=status_filter,
        department=department,
        owner_id=owner_id,
        overdue=overdue,
        sort=sort,
        order=order,
        assigned_to_me=assigned_to_me,
    )


@router.post("/bulk-approve", response_model=BulkApproveResponse)
def bulk_approve_requisitions(
    body: BulkApproveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> BulkApproveResponse:
    return lifecycle_service.bulk_approve_requisitions(db, body.ids, current_user)


@router.get("/{requisition_id}", response_model=RequisitionDetailResponse)
def get_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RequisitionDetailResponse:
    return req_service.get_requisition_detail(db, requisition_id, current_user)


@router.patch("/{requisition_id}", response_model=RequisitionDetailResponse)
def update_requisition(
    requisition_id: int,
    body: RequisitionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> RequisitionDetailResponse:
    return req_service.update_requisition(db, requisition_id, body, current_user)


@router.post("/{requisition_id}/archive", response_model=RequisitionDetailResponse)
def archive_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return req_service.archive_requisition(db, requisition_id, current_user)


@router.post("/{requisition_id}/restore", response_model=RequisitionDetailResponse)
def restore_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return req_service.restore_requisition(db, requisition_id, current_user)


@router.post("/{requisition_id}/submit", response_model=RequisitionDetailResponse)
def submit_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> RequisitionDetailResponse:
    return lifecycle_service.submit_requisition(db, requisition_id, current_user)


@router.post("/{requisition_id}/approve", response_model=RequisitionDetailResponse)
def approve_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return lifecycle_service.approve_requisition(db, requisition_id, current_user)


@router.post("/{requisition_id}/reject", response_model=RequisitionDetailResponse)
def reject_requisition(
    requisition_id: int,
    body: RejectRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return lifecycle_service.reject_requisition(db, requisition_id, body, current_user)


@router.post("/{requisition_id}/order", response_model=RequisitionDetailResponse)
def order_requisition(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return lifecycle_service.order_requisition(db, requisition_id, current_user)


@router.post(
    "/{requisition_id}/lines",
    response_model=LineItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_line_item(
    requisition_id: int,
    body: LineItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> LineItemResponse:
    return req_service.add_line_item(db, requisition_id, body, current_user)


@router.patch("/{requisition_id}/lines/{line_id}", response_model=LineItemResponse)
def update_line_item(
    requisition_id: int,
    line_id: int,
    body: LineItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> LineItemResponse:
    return req_service.update_line_item(db, requisition_id, line_id, body, current_user)


@router.delete(
    "/{requisition_id}/lines/{line_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_line_item(
    requisition_id: int,
    line_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_requester),
) -> Response:
    req_service.delete_line_item(db, requisition_id, line_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{requisition_id}/lines/{line_id}/receipts",
    response_model=RequisitionDetailResponse,
)
def record_receipt(
    requisition_id: int,
    line_id: int,
    body: ReceiptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return lifecycle_service.record_receipt(
        db, requisition_id, line_id, body, current_user
    )


@router.patch(
    "/{requisition_id}/needed-by",
    response_model=RequisitionDetailResponse,
)
def extend_needed_by(
    requisition_id: int,
    body: NeededByExtendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return lifecycle_service.extend_needed_by(db, requisition_id, body, current_user)


@router.put(
    "/{requisition_id}/approvers/{approver_id}",
    response_model=RequisitionDetailResponse,
)
def assign_approver(
    requisition_id: int,
    approver_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return assignment_service.assign_approver(
        db, requisition_id, approver_id, current_user
    )


@router.delete(
    "/{requisition_id}/approvers/{approver_id}",
    response_model=RequisitionDetailResponse,
)
def remove_approver(
    requisition_id: int,
    approver_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> RequisitionDetailResponse:
    return assignment_service.remove_approver(
        db, requisition_id, approver_id, current_user
    )


@router.get("/{requisition_id}/timeline", response_model=RequisitionTimelineResponse)
def get_requisition_timeline(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RequisitionTimelineResponse:
    return req_service.get_requisition_timeline(db, requisition_id, current_user)


@router.post(
    "/{requisition_id}/comments",
    response_model=RequisitionTimelineEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    requisition_id: int,
    body: CommentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RequisitionTimelineEntryResponse:
    return req_service.add_comment(db, requisition_id, body, current_user)
