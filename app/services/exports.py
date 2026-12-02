import csv
import io
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Requisition, User
from . import overdue as overdue_service
from .requisitions import _build_totals_subquery

CSV_HEADERS = [
    "requisition_id",
    "title",
    "vendor_name",
    "department",
    "owner_email",
    "total",
    "needed_by",
    "overdue",
    "archived",
]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_text(value: str) -> str:
    """Prevent CSV formula injection by prefixing risky leading characters with a single quote."""
    if value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def build_open_commitments_csv(db: Session) -> tuple[bytes, str]:
    """Export all ordered requisitions (archived or not) as UTF-8-BOM CSV in one query."""
    today = overdue_service.current_date()
    totals_subq = _build_totals_subquery()
    total_expr = func.coalesce(totals_subq.c.total, Decimal("0.00"))
    overdue_expr = overdue_service.overdue_sql_expr(today)

    rows = db.execute(
        select(
            Requisition.id,
            Requisition.title,
            Requisition.vendor_name,
            Requisition.department,
            User.email.label("owner_email"),
            total_expr.label("total"),
            Requisition.needed_by,
            overdue_expr.label("is_overdue"),
            Requisition.archived_at.is_not(None).label("is_archived"),
        )
        .join(User, Requisition.owner_id == User.id)
        .outerjoin(totals_subq, Requisition.id == totals_subq.c.requisition_id)
        .where(Requisition.status == "ordered")
        .order_by(Requisition.needed_by.asc(), Requisition.id.asc())
    ).all()

    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    for row in rows:
        writer.writerow(
            [
                row.id,
                _sanitize_csv_text(row.title),
                _sanitize_csv_text(row.vendor_name),
                _sanitize_csv_text(row.department),
                _sanitize_csv_text(row.owner_email),
                f"{Decimal(row.total).quantize(Decimal('0.01'))}",
                row.needed_by.isoformat(),
                "yes" if row.is_overdue else "no",
                "yes" if row.is_archived else "no",
            ]
        )

    filename = f"open-commitments-{today.isoformat()}.csv"
    return buf.getvalue().encode("utf-8-sig"), filename
