"""add_principal_reasons

Stores the grouped, eligibility-filtered principal reasons with each audit record.

Revision ID: c2e8f5a1d6b4
Revises: b7c4d1e9f2a3
Create Date: 2026-10-06 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c2e8f5a1d6b4'
down_revision: Union[str, Sequence[str], None] = 'b7c4d1e9f2a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable: records written before this migration have model factors only.
    op.add_column(
        'assessment_audit',
        sa.Column('principal_reasons', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('assessment_audit', 'principal_reasons')
