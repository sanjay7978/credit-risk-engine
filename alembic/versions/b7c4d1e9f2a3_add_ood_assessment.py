"""add_ood_assessment

Stores the advisory out-of-distribution check with each audit record.

Revision ID: b7c4d1e9f2a3
Revises: e8a1d2c3b4a5
Create Date: 2026-10-06 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b7c4d1e9f2a3'
down_revision: Union[str, Sequence[str], None] = 'e8a1d2c3b4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable: records written before this migration were never checked.
    op.add_column(
        'assessment_audit',
        sa.Column('ood_assessment', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('assessment_audit', 'ood_assessment')
