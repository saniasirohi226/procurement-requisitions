"""add requisition_approvers and receipts tables

Revision ID: 3c1a0b615669
Revises: a886ce47a837
Create Date: 2026-12-01 12:52:14.205269

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3c1a0b615669'
down_revision: Union[str, Sequence[str], None] = 'a886ce47a837'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Create requisition_approvers table
    op.create_table(
        'requisition_approvers',
        sa.Column('requisition_id', sa.Integer(), nullable=False),
        sa.Column('approver_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['approver_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['requisition_id'], ['requisitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('requisition_id', 'approver_id'),
    )
    op.create_index(
        'ix_requisition_approvers_approver_id',
        'requisition_approvers',
        ['approver_id'],
        unique=False,
    )

    # 2. Create receipts table
    op.create_table(
        'receipts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('line_item_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('recorded_by', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('quantity > 0', name='ck_receipts_quantity_positive'),
        sa.ForeignKeyConstraint(['line_item_id'], ['line_items.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['recorded_by'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_receipts_line_item_id', 'receipts', ['line_item_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_receipts_line_item_id', table_name='receipts')
    op.drop_table('receipts')

    op.drop_index('ix_requisition_approvers_approver_id', table_name='requisition_approvers')
    op.drop_table('requisition_approvers')
