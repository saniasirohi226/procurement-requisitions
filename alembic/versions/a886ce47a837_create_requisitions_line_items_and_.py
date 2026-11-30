"""create requisitions line_items and requisition_events

Revision ID: a886ce47a837
Revises: 1a0e6c2c90f0
Create Date: 2026-11-30 19:09:36.982075

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a886ce47a837'
down_revision: Union[str, Sequence[str], None] = '1a0e6c2c90f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. Create requisitions table
    op.create_table(
        'requisitions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('vendor_name', sa.Text(), nullable=False),
        sa.Column('department', sa.Text(), nullable=False),
        sa.Column('needed_by', sa.Date(), nullable=False),
        sa.Column('status', sa.Text(), server_default='draft', nullable=False),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'ordered', 'received')",
            name='ck_requisitions_status',
        ),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_requisitions_owner_id', 'requisitions', ['owner_id'], unique=False)
    op.create_index('ix_requisitions_status', 'requisitions', ['status'], unique=False)

    # 2. Create line_items table
    op.create_table(
        'line_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('requisition_id', sa.Integer(), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('ordered_qty', sa.Integer(), nullable=False),
        sa.Column('unit_price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('received_qty', sa.Integer(), server_default='0', nullable=False),
        sa.CheckConstraint('ordered_qty > 0', name='ck_line_items_ordered_qty_positive'),
        sa.CheckConstraint('unit_price >= 0', name='ck_line_items_unit_price_non_negative'),
        sa.CheckConstraint(
            'received_qty >= 0 AND received_qty <= ordered_qty',
            name='ck_line_items_received_qty_valid',
        ),
        sa.ForeignKeyConstraint(['requisition_id'], ['requisitions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_line_items_requisition_id', 'line_items', ['requisition_id'], unique=False)

    # 3. Create requisition_events table
    op.create_table(
        'requisition_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('requisition_id', sa.Integer(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.Text(), nullable=False),
        sa.Column('entity_type', sa.Text(), nullable=False),
        sa.Column('old_status', sa.Text(), nullable=True),
        sa.Column('new_status', sa.Text(), nullable=True),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('changes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            "event_type IN ("
            "'created', 'updated', 'deleted', 'status_change', 'rejection', "
            "'receipt', 'comment', 'archived', 'restored', 'needed_by_extended'"
            ")",
            name='ck_requisition_events_event_type',
        ),
        sa.CheckConstraint(
            "entity_type IN ('requisition', 'line_item')",
            name='ck_requisition_events_entity_type',
        ),
        sa.CheckConstraint(
            "event_type <> 'rejection' OR (reason IS NOT NULL AND length(trim(reason)) > 0)",
            name='ck_requisition_events_rejection_reason',
        ),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['requisition_id'], ['requisitions.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_requisition_events_requisition_id', 'requisition_events', ['requisition_id'], unique=False)
    op.create_index('ix_requisition_events_created_at', 'requisition_events', ['created_at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # Drop in reverse dependency order
    op.drop_index('ix_requisition_events_created_at', table_name='requisition_events')
    op.drop_index('ix_requisition_events_requisition_id', table_name='requisition_events')
    op.drop_table('requisition_events')

    op.drop_index('ix_line_items_requisition_id', table_name='line_items')
    op.drop_table('line_items')

    op.drop_index('ix_requisitions_status', table_name='requisitions')
    op.drop_index('ix_requisitions_owner_id', table_name='requisitions')
    op.drop_table('requisitions')
