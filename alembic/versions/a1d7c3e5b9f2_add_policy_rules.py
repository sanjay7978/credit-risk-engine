"""add_policy_rules

Stores the hard policy rules that fired (if any) with each audit record.

Revision ID: a1d7c3e5b9f2
Revises: f2b8d4a6c1e9
Create Date: 2026-12-14 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a1d7c3e5b9f2'
down_revision: Union[str, Sequence[str], None] = 'f2b8d4a6c1e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable: records written before the hard rules existed have none recorded.
    op.add_column(
        'assessment_audit',
        sa.Column('policy_rules', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('assessment_audit', 'policy_rules')
