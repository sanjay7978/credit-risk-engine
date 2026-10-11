"""add_decision_letters

Letters drafted for applicants of recorded cases (AI-worded or template).

Revision ID: c6f1a8e2d4b7
Revises: b5e7d3f9a2c4
Create Date: 2026-10-11 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c6f1a8e2d4b7'
down_revision: Union[str, Sequence[str], None] = 'b5e7d3f9a2c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('decision_letters',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('letter_id', sa.String(length=36), nullable=False),
        sa.Column('assessment_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('generated_by', sa.String(length=20), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=True),
        sa.Column('prompt_version', sa.String(length=40), nullable=False),
        sa.Column('fallback_reason', sa.String(length=300), nullable=True),
        sa.Column('content', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessment_audit.assessment_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_decision_letters_letter_id'), 'decision_letters', ['letter_id'], unique=True)
    op.create_index(op.f('ix_decision_letters_assessment_id'), 'decision_letters', ['assessment_id'], unique=False)
    op.create_index(op.f('ix_decision_letters_created_at'), 'decision_letters', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_decision_letters_created_at'), table_name='decision_letters')
    op.drop_index(op.f('ix_decision_letters_assessment_id'), table_name='decision_letters')
    op.drop_index(op.f('ix_decision_letters_letter_id'), table_name='decision_letters')
    op.drop_table('decision_letters')
