from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import require_approver
from ..services import users as users_service
from .auth import UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserResponse])
def list_users(
    role: Literal["requester", "approver"] | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> list[UserResponse]:
    users = users_service.list_users(db, role=role)
    return [UserResponse.model_validate(u) for u in users]
