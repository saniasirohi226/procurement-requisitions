from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Requisition, User
from app.schemas.requisitions import LineItemCreate, ReceiptCreate, RequisitionCreate
from app.security import hash_password
from app.services import assignments as assignment_service
from app.services import lifecycle as lifecycle_service
from app.services import overdue as overdue_service
from app.services import requisitions as req_service

# Single shared demo password recorded in SUBMISSION.md
DEMO_PASSWORD = "Password123!"


class SeedUser(NamedTuple):
    email: str
    role: str
    approval_limit: Decimal | None


class SeedLineItem(NamedTuple):
    description: str
    ordered_qty: int
    unit_price: Decimal
    received_qty: int = 0


class SeedRequisition(NamedTuple):
    title: str
    owner_email: str
    vendor_name: str
    department: str
    needed_by_offset_days: int
    target_status: str
    lines: tuple[SeedLineItem, ...]
    assigned_approver_emails: tuple[str, ...] = ()
    approver_email: str | None = None
    order_actor_email: str | None = None
    receipt_actor_email: str | None = None


DEMO_USERS: list[SeedUser] = [
    SeedUser(email="requester1@demo.com", role="requester", approval_limit=None),
    SeedUser(email="requester2@demo.com", role="requester", approval_limit=None),
    SeedUser(email="lead@demo.com", role="approver", approval_limit=Decimal("5000.00")),
    SeedUser(email="head@demo.com", role="approver", approval_limit=Decimal("50000.00")),
    SeedUser(email="ceo@demo.com", role="approver", approval_limit=Decimal("250000.00")),
]


DEMO_REQUISITIONS: list[SeedRequisition] = [
    SeedRequisition(
        title="[DEMO-01] Ergonomic Desk Refresh",
        owner_email="requester1@demo.com",
        vendor_name="ErgoCraft Office",
        department="Operations",
        needed_by_offset_days=21,
        target_status="draft",
        lines=(
            SeedLineItem("Standing Desk Frame", 4, Decimal("385.00")),
            SeedLineItem("Dual Monitor Arm", 4, Decimal("95.00")),
        ),
    ),
    SeedRequisition(
        title="[DEMO-02] Lab Calibration Kit",
        owner_email="requester1@demo.com",
        vendor_name="Precision Instruments",
        department="Engineering",
        needed_by_offset_days=10,
        target_status="submitted",
        lines=(
            SeedLineItem("Torque Wrench Set", 3, Decimal("420.00")),
            SeedLineItem("Digital Multimeter", 5, Decimal("240.00")),
        ),
        assigned_approver_emails=("lead@demo.com",),
    ),
    SeedRequisition(
        title="[DEMO-03] CNC Spindle Replacement",
        owner_email="requester2@demo.com",
        vendor_name="Haas Industrial Supply",
        department="Manufacturing",
        needed_by_offset_days=7,
        target_status="submitted",
        lines=(
            SeedLineItem("High-Speed Spindle Cartridge", 1, Decimal("14500.00")),
            SeedLineItem("Coolant Pump Assembly", 2, Decimal("1850.00")),
        ),
        assigned_approver_emails=("head@demo.com",),
    ),
    SeedRequisition(
        title="[DEMO-04] Server Rack & UPS Upgrade",
        owner_email="requester2@demo.com",
        vendor_name="CoreNet Systems",
        department="IT",
        needed_by_offset_days=14,
        target_status="approved",
        lines=(
            SeedLineItem("42U Server Cabinet", 2, Decimal("2100.00")),
            SeedLineItem("Online UPS 3000VA", 4, Decimal("1650.00")),
        ),
        assigned_approver_emails=("head@demo.com",),
        approver_email="head@demo.com",
    ),
    SeedRequisition(
        title="[DEMO-05] Safety PPE Restock",
        owner_email="requester1@demo.com",
        vendor_name="SafeWorks Gear",
        department="Warehouse",
        needed_by_offset_days=-3,
        target_status="ordered",
        lines=(
            SeedLineItem("Steel-Toe Work Boots", 10, Decimal("115.00"), received_qty=6),
            SeedLineItem("Cut-Resistant Gloves (Box)", 20, Decimal("45.00"), received_qty=0),
        ),
        assigned_approver_emails=("lead@demo.com",),
        approver_email="lead@demo.com",
        order_actor_email="lead@demo.com",
        receipt_actor_email="lead@demo.com",
    ),
    SeedRequisition(
        title="[DEMO-06] Packaging Film & Pallets",
        owner_email="requester2@demo.com",
        vendor_name="Midwest Packaging Co",
        department="Logistics",
        needed_by_offset_days=5,
        target_status="ordered",
        lines=(
            SeedLineItem("Stretch Wrap Rolls (Pallet)", 8, Decimal("310.00")),
            SeedLineItem("Heat-Treated Wood Pallets", 40, Decimal("28.50")),
        ),
        approver_email="lead@demo.com",
        order_actor_email="lead@demo.com",
    ),
    SeedRequisition(
        title="[DEMO-07] Automated Optical Inspection Unit",
        owner_email="requester1@demo.com",
        vendor_name="VisionTech Robotics",
        department="Quality Assurance",
        needed_by_offset_days=-1,
        target_status="received",
        lines=(
            SeedLineItem("AOI Benchtop Scanner", 1, Decimal("68500.00"), received_qty=1),
            SeedLineItem("Calibration Target Plate Set", 2, Decimal("1250.00"), received_qty=2),
        ),
        assigned_approver_emails=("ceo@demo.com",),
        approver_email="ceo@demo.com",
        order_actor_email="head@demo.com",
        receipt_actor_email="head@demo.com",
    ),
]


def seed_users(db: Session) -> dict[str, list[str]]:
    """Idempotently seed the 5 demo users into the provided database session."""
    summary: dict[str, list[str]] = {"created": [], "skipped": []}

    for item in DEMO_USERS:
        email_clean = item.email.strip().lower()
        existing = db.scalar(select(User).where(User.email == email_clean))
        if existing:
            summary["skipped"].append(email_clean)
            continue

        user = User(
            email=email_clean,
            password_hash=hash_password(DEMO_PASSWORD),
            role=item.role,
            approval_limit=item.approval_limit,
        )
        db.add(user)
        summary["created"].append(email_clean)

    db.commit()
    return summary


def seed_requisitions(
    db: Session, *, base_date: date | None = None
) -> dict[str, list[str]]:
    """Idempotently seed representative demo requisitions across all lifecycle statuses."""
    summary: dict[str, list[str]] = {"created": [], "skipped": []}
    reference_date = base_date if base_date is not None else overdue_service.current_date()

    users_by_email = {
        user.email: user
        for user in db.scalars(
            select(User).where(User.email.in_([u.email for u in DEMO_USERS]))
        ).all()
    }

    for spec in DEMO_REQUISITIONS:
        existing_id = db.scalar(
            select(Requisition.id).where(Requisition.title == spec.title)
        )
        if existing_id is not None:
            summary["skipped"].append(spec.title)
            continue

        owner = users_by_email.get(spec.owner_email)
        if owner is None:
            raise RuntimeError(
                f"Required demo user '{spec.owner_email}' must exist before seeding requisitions."
            )

        needed_by = reference_date + timedelta(days=spec.needed_by_offset_days)
        created_detail = req_service.create_requisition(
            db,
            RequisitionCreate(
                title=spec.title,
                vendor_name=spec.vendor_name,
                department=spec.department,
                needed_by=needed_by,
            ),
            owner,
        )
        req_id = created_detail.id

        line_ids: list[int] = []
        for line_spec in spec.lines:
            line_resp = req_service.add_line_item(
                db,
                req_id,
                LineItemCreate(
                    description=line_spec.description,
                    ordered_qty=line_spec.ordered_qty,
                    unit_price=line_spec.unit_price,
                ),
                owner,
            )
            line_ids.append(line_resp.id)

        if spec.target_status in ("submitted", "approved", "ordered", "received"):
            lifecycle_service.submit_requisition(db, req_id, owner)

        if spec.assigned_approver_emails:
            acting_approver = users_by_email.get(
                spec.approver_email or spec.assigned_approver_emails[0]
            )
            if acting_approver is None:
                raise RuntimeError("Assigned demo approver is missing.")
            for target_email in spec.assigned_approver_emails:
                target_approver = users_by_email.get(target_email)
                if target_approver is None:
                    raise RuntimeError(f"Required demo approver '{target_email}' is missing.")
                assignment_service.assign_approver(
                    db, req_id, target_approver.id, acting_approver
                )

        if spec.target_status in ("approved", "ordered", "received"):
            approver = users_by_email.get(spec.approver_email or "")
            if approver is None:
                raise RuntimeError(f"Approver required for '{spec.title}'.")
            lifecycle_service.approve_requisition(db, req_id, approver)

        if spec.target_status in ("ordered", "received"):
            order_actor = users_by_email.get(spec.order_actor_email or "")
            if order_actor is None:
                raise RuntimeError(f"Order actor required for '{spec.title}'.")
            lifecycle_service.order_requisition(db, req_id, order_actor)

            receipt_actor = users_by_email.get(spec.receipt_actor_email or "")
            for line_id, line_spec in zip(line_ids, spec.lines):
                if line_spec.received_qty > 0:
                    if receipt_actor is None:
                        raise RuntimeError(f"Receipt actor required for '{spec.title}'.")
                    lifecycle_service.record_receipt(
                        db,
                        req_id,
                        line_id,
                        ReceiptCreate(quantity=line_spec.received_qty),
                        receipt_actor,
                    )

        summary["created"].append(spec.title)

    return summary


def seed_all(db: Session) -> dict[str, dict[str, list[str]]]:
    """Idempotently seed all demo users and demo requisitions."""
    users_summary = seed_users(db)
    requisitions_summary = seed_requisitions(db)
    return {"users": users_summary, "requisitions": requisitions_summary}


def main() -> None:
    db = SessionLocal()
    try:
        summary = seed_all(db)
        for email in summary["users"]["created"]:
            print(f"Created user: {email}")
        for email in summary["users"]["skipped"]:
            print(f"Skipped user (already exists): {email}")
        for title in summary["requisitions"]["created"]:
            print(f"Created requisition: {title}")
        for title in summary["requisitions"]["skipped"]:
            print(f"Skipped requisition (already exists): {title}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
