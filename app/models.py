from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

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

    # Relationships
    requisitions: Mapped[list["Requisition"]] = relationship(
        back_populates="owner"
    )
    events: Mapped[list["RequisitionEvent"]] = relationship(
        back_populates="actor"
    )


class Requisition(Base):
    """Purchase requisition submitted by a requester and tracked through receiving."""

    __tablename__ = "requisitions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'ordered', 'received')",
            name="ck_requisitions_status",
        ),
        Index("ix_requisitions_owner_id", "owner_id"),
        Index("ix_requisitions_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    vendor_name: Mapped[str] = mapped_column(Text, nullable=False)
    department: Mapped[str] = mapped_column(Text, nullable=False)
    needed_by: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="draft", server_default="draft"
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    owner: Mapped["User"] = relationship(back_populates="requisitions")
    line_items: Mapped[list["LineItem"]] = relationship(
        back_populates="requisition",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    events: Mapped[list["RequisitionEvent"]] = relationship(
        back_populates="requisition",
        passive_deletes="all",
    )
    assigned_approvers: Mapped[list["User"]] = relationship(
        secondary="requisition_approvers",
        passive_deletes=True,
    )


class LineItem(Base):
    """Individual line item belonging to a requisition."""

    __tablename__ = "line_items"
    __table_args__ = (
        CheckConstraint("ordered_qty > 0", name="ck_line_items_ordered_qty_positive"),
        CheckConstraint("unit_price >= 0", name="ck_line_items_unit_price_non_negative"),
        CheckConstraint(
            "received_qty >= 0 AND received_qty <= ordered_qty",
            name="ck_line_items_received_qty_valid",
        ),
        Index("ix_line_items_requisition_id", "requisition_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requisition_id: Mapped[int] = mapped_column(
        ForeignKey("requisitions.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    ordered_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    received_qty: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # Relationships
    requisition: Mapped["Requisition"] = relationship(back_populates="line_items")
    receipts: Mapped[list["Receipt"]] = relationship(
        back_populates="line_item",
        passive_deletes="all",
    )


class RequisitionEvent(Base):
    """Append-only timeline tracking every change and action on a requisition."""

    __tablename__ = "requisition_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'created', 'updated', 'deleted', 'status_change', 'rejection', "
            "'receipt', 'comment', 'archived', 'restored', 'needed_by_extended'"
            ")",
            name="ck_requisition_events_event_type",
        ),
        CheckConstraint(
            "entity_type IN ('requisition', 'line_item')",
            name="ck_requisition_events_entity_type",
        ),
        CheckConstraint(
            "event_type <> 'rejection' OR (reason IS NOT NULL AND length(trim(reason)) > 0)",
            name="ck_requisition_events_rejection_reason",
        ),
        Index("ix_requisition_events_requisition_id", "requisition_id"),
        Index("ix_requisition_events_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requisition_id: Mapped[int] = mapped_column(
        ForeignKey("requisitions.id", ondelete="RESTRICT"), nullable=False
    )
    actor_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    old_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changes: Mapped[dict | None] = mapped_column(
        JSONB().with_variant(JSON(), "sqlite"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )

    # Relationships
    requisition: Mapped["Requisition"] = relationship(back_populates="events")
    actor: Mapped["User"] = relationship(back_populates="events")


class RequisitionApprover(Base):
    """Many-to-many link assigning approvers to a requisition.

    Note: A cross-table CHECK cannot verify users.role = 'approver',
    so the approver role requirement is enforced in application code.
    """

    __tablename__ = "requisition_approvers"
    __table_args__ = (
        Index("ix_requisition_approvers_approver_id", "approver_id"),
    )

    requisition_id: Mapped[int] = mapped_column(
        ForeignKey("requisitions.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    approver_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        primary_key=True,
        nullable=False,
    )


class Receipt(Base):
    """Append-only receipt history recording goods received against a line item."""

    __tablename__ = "receipts"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_receipts_quantity_positive"),
        Index("ix_receipts_line_item_id", "line_item_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    line_item_id: Mapped[int] = mapped_column(
        ForeignKey("line_items.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )

    # Relationships
    line_item: Mapped["LineItem"] = relationship(back_populates="receipts")
    recorder: Mapped["User"] = relationship()


class AlertDismissal(Base):
    """Per-approver alert dismissal snapshot tied to a requisition's needed_by date."""

    __tablename__ = "alert_dismissals"
    __table_args__ = (
        UniqueConstraint(
            "requisition_id",
            "approver_id",
            name="uq_alert_dismissals_requisition_approver",
        ),
        Index("ix_alert_dismissals_approver_id", "approver_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requisition_id: Mapped[int] = mapped_column(
        ForeignKey("requisitions.id", ondelete="CASCADE"), nullable=False
    )
    approver_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    needed_by_snapshot: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )

    # Relationships
    requisition: Mapped["Requisition"] = relationship()
    approver: Mapped["User"] = relationship()
