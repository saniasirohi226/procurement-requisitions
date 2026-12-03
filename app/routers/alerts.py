from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas.alerts import (
    AlertCountResponse,
    AlertDismissResponse,
    AlertListResponse,
)
from ..security import get_current_user, require_approver
from ..services import alerts as alert_service

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertListResponse)
def get_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertListResponse:
    return alert_service.list_alerts(db, current_user)


@router.get("/count", response_model=AlertCountResponse)
def get_alerts_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertCountResponse:
    return alert_service.count_alerts(db, current_user)


@router.post("/{requisition_id}/dismiss", response_model=AlertDismissResponse)
def dismiss_alert(
    requisition_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> AlertDismissResponse:
    return alert_service.dismiss_alert(db, requisition_id, current_user)
