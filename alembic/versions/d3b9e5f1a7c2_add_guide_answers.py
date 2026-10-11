"""add_guide_answers

Answers the project guide gave to opening questions, reused when the same question is asked.

Revision ID: d3b9e5f1a7c2
Revises: c6f1a8e2d4b7
Create Date: 2026-10-11 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd3b9e5f1a7c2'
down_revision: Union[str, Sequence[str], None] = 'c6f1a8e2d4b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('guide_answers',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('question_key', sa.String(length=500), nullable=False),
        sa.Column('corpus_version', sa.String(length=32), nullable=False),
        sa.Column('question', sa.String(length=1000), nullable=False),
        sa.Column('answer', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('hits', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_hit_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_guide_answers_key_version', 'guide_answers', ['question_key', 'corpus_version'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_guide_answers_key_version', table_name='guide_answers')
    op.drop_table('guide_answers')
