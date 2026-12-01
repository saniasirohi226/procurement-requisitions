from collections.abc import Sequence
from datetime import date, datetime, timezone

from sqlalchemy import and_, exists, select

from ..models import LineItem, Requisition


def current_date() -> date:
    """Return today's UTC date; single seam so tests can replace it."""
    return datetime.now(timezone.utc).date()


def is_requisition_overdue(
    req: Requisition,
    lines: Sequence[LineItem] | None = None,
    *,
    today: date | None = None,
) -> bool:
    """Return True iff an ordered requisition is past needed_by with at least one short line."""
    target_date = today if today is not None else current_date()
    if req.status != "ordered" or req.needed_by >= target_date:
        return False

    items = req.line_items if lines is None else lines
    return any(line.received_qty < line.ordered_qty for line in items)


def overdue_sql_expr(today: date | None = None):
    """Return a SQL boolean expression matching overdue requisitions."""
    target_date = today if today is not None else current_date()
    has_short_line = exists(
        select(LineItem.id).where(
            LineItem.requisition_id == Requisition.id,
            LineItem.received_qty < LineItem.ordered_qty,
        )
    )
    return and_(
        Requisition.status == "ordered",
        Requisition.needed_by < target_date,
        has_short_line,
    )
