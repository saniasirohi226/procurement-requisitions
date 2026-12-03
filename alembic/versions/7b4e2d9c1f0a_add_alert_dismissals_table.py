"""add alert_dismissals table

Revision ID: 7b4e2d9c1f0a
Revises: 3c1a0b615669
Create Date: 2026-12-03 12:41:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7b4e2d9c1f0a'
down_revision: Union[str, Sequence[str], None] = '3c1a0b615669'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'alert_dismissals',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('requisition_id', sa.Integer(), nullable=False),
        sa.Column('approver_id', sa.Integer(), nullable=False),
        sa.Column('needed_by_snapshot', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['approver_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['requisition_id'], ['requisitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('requisition_id', 'approver_id', name='uq_alert_dismissals_requisition_approver'),
    )
    op.create_index('ix_alert_dismissals_approver_id', 'alert_dismissals', ['approver_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_alert_dismissals_approver_id', table_name='alert_dismissals')
    op.drop_table('alert_dismissals')
