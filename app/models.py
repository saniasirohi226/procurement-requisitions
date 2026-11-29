from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    """Account for a requester or an approver."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('requester', 'approver')", name="ck_users_role"),
        CheckConstraint(
            "(role = 'requester' AND approval_limit IS NULL) "
            "OR (role = 'approver' AND approval_limit IS NOT NULL)",
            name="ck_users_approval_limit_by_role",
        ),
        CheckConstraint(
            "approval_limit IS NULL OR approval_limit >= 0",
            name="ck_users_approval_limit_non_negative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    approval_limit: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
