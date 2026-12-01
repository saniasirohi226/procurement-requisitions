from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from app.models import LineItem, Receipt, Requisition


def _make_line_with_receipt(db_session, users):
    """Insert a requisition, one line and one receipt directly (no API)."""
    req = Requisition(
        owner_id=users["requester1"].id,
        title="Schema test",
        vendor_name="Vendor",
        department="IT",
        needed_by=date(2026, 12, 31),
    )
    db_session.add(req)
    db_session.flush()

    line = LineItem(
        requisition_id=req.id,
        description="Item",
        ordered_qty=5,
        unit_price=Decimal("10.00"),
    )
    db_session.add(line)
    db_session.flush()

    receipt = Receipt(
        line_item_id=line.id,
        quantity=2,
        recorded_by=users["approver_5k"].id,
    )
    db_session.add(receipt)
    db_session.commit()
    return req.id, line.id


def test_line_with_receipts_cannot_be_deleted_through_the_orm(db_session, users):
    _, line_id = _make_line_with_receipt(db_session, users)
    line = db_session.get(LineItem, line_id)

    db_session.delete(line)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # The line and its receipt are still there
    assert db_session.get(LineItem, line_id) is not None


def test_line_with_receipts_cannot_be_deleted_with_raw_sql(db_session, users):
    _, line_id = _make_line_with_receipt(db_session, users)

    with pytest.raises(IntegrityError):
        db_session.execute(delete(LineItem).where(LineItem.id == line_id))
        db_session.commit()
    db_session.rollback()


def test_requisition_with_receipted_lines_cannot_be_deleted(db_session, users):
    req_id, _ = _make_line_with_receipt(db_session, users)

    # Deleting the requisition cascades to its lines, but a line that has
    # receipts is protected by ON DELETE RESTRICT, so the whole delete fails.
    with pytest.raises(IntegrityError):
        db_session.execute(delete(Requisition).where(Requisition.id == req_id))
        db_session.commit()
    db_session.rollback()

    assert db_session.get(Requisition, req_id) is not None


def test_receipt_quantity_must_be_positive(db_session, users):
    _, line_id = _make_line_with_receipt(db_session, users)

    db_session.add(
        Receipt(line_item_id=line_id, quantity=0, recorded_by=users["approver_5k"].id)
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()