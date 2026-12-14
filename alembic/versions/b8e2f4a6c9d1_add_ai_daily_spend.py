"""add_ai_daily_spend

Stores the estimated AI spend per UTC day so the daily budget survives API restarts.

Revision ID: b8e2f4a6c9d1
Revises: a1d7c3e5b9f2
Create Date: 2026-12-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b8e2f4a6c9d1'
down_revision: Union[str, Sequence[str], None] = 'a1d7c3e5b9f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ai_daily_spend',
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('spent_usd', sa.Float(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('day'),
    )


def downgrade() -> None:
    op.drop_table('ai_daily_spend')
