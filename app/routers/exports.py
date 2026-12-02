from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import require_approver
from ..services import exports as export_service

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/open-commitments.csv")
def export_open_commitments_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_approver),
) -> Response:
    payload, filename = export_service.build_open_commitments_csv(db)
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
