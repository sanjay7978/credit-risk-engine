"""add_counteroffers

Counteroffers issued on declined or referred cases, stored beside the immutable assessment.

Revision ID: a4f6c2d8e3b1
Revises: d9a3b6c8e1f7
Create Date: 2026-10-08 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a4f6c2d8e3b1'
down_revision: Union[str, Sequence[str], None] = 'd9a3b6c8e1f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('counteroffers',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('offer_id', sa.String(length=36), nullable=False),
        sa.Column('assessment_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('issued_by', sa.String(length=100), nullable=False),
        sa.Column('note', sa.String(length=1000), nullable=False),
        sa.Column('model_decision', sa.String(length=30), nullable=False),
        sa.Column('requested_amount', sa.Float(), nullable=False),
        sa.Column('offered_amount', sa.Float(), nullable=False),
        sa.Column('months', sa.Integer(), nullable=False),
        sa.Column('apr', sa.Float(), nullable=False),
        sa.Column('monthly_payment', sa.Float(), nullable=False),
        sa.Column('offered_pd', sa.Float(), nullable=False),
        sa.Column('offered_decision', sa.String(length=20), nullable=False),
        sa.Column('expected_profit', sa.Float(), nullable=False),
        sa.Column('policy_version', sa.String(length=50), nullable=False),
        sa.Column('pricing_version', sa.String(length=60), nullable=False),
        sa.Column('pricing_assumptions', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_audit.assessment_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_counteroffers_offer_id'), 'counteroffers', ['offer_id'], unique=True)
    op.create_index(op.f('ix_counteroffers_assessment_id'), 'counteroffers', ['assessment_id'], unique=True)
    op.create_index(op.f('ix_counteroffers_created_at'), 'counteroffers', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_counteroffers_created_at'), table_name='counteroffers')
    op.drop_index(op.f('ix_counteroffers_assessment_id'), table_name='counteroffers')
    op.drop_index(op.f('ix_counteroffers_offer_id'), table_name='counteroffers')
    op.drop_table('counteroffers')
