from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import User
from app.security import hash_password

# Single shared demo password recorded in SUBMISSION.md
DEMO_PASSWORD = "Password123!"


class SeedUser(NamedTuple):
    email: str
    role: str
    approval_limit: Decimal | None


DEMO_USERS: list[SeedUser] = [
    SeedUser(email="requester1@demo.com", role="requester", approval_limit=None),
    SeedUser(email="requester2@demo.com", role="requester", approval_limit=None),
    SeedUser(email="lead@demo.com", role="approver", approval_limit=Decimal("5000.00")),
    SeedUser(email="head@demo.com", role="approver", approval_limit=Decimal("50000.00")),
    SeedUser(email="ceo@demo.com", role="approver", approval_limit=Decimal("250000.00")),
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


def main() -> None:
    db = SessionLocal()
    try:
        summary = seed_users(db)
        if summary["created"]:
            for email in summary["created"]:
                print(f"Created: {email}")
        if summary["skipped"]:
            for email in summary["skipped"]:
                print(f"Skipped (already exists): {email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
