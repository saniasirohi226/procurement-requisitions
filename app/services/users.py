from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User


def list_users(db: Session, *, role: str | None = None) -> list[User]:
    """Return users ordered by id, optionally filtered by role."""
    stmt = select(User).order_by(User.id.asc())
    if role is not None:
        stmt = stmt.where(User.role == role)
    return list(db.scalars(stmt).all())
