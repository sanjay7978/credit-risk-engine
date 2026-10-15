"""add_uncertainty

Stores the advisory PD range and band-ambiguity flag with each audit record.

Revision ID: f2b8d4a6c1e9
Revises: d3b9e5f1a7c2
Create Date: 2026-10-15 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'f2b8d4a6c1e9'
down_revision: Union[str, Sequence[str], None] = 'd3b9e5f1a7c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable: records written before this migration have no range.
    op.add_column(
        'assessment_audit',
        sa.Column('uncertainty', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('assessment_audit', 'uncertainty')
