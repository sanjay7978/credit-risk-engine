"""add_audit_source

Marks guided-tour demo cases so they stay out of the real ledger's aggregates.

No backfill: the tour submits the high-risk sample preset, which any visitor can also submit
from the intake page, so existing rows cannot be reliably told apart. Earlier tour cases stay
'live'.

Revision ID: c1a5e7b9d3f2
Revises: b8e2f4a6c9d1
Create Date: 2026-12-14 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c1a5e7b9d3f2'
down_revision: Union[str, Sequence[str], None] = 'b8e2f4a6c9d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('assessment_audit', sa.Column('source', sa.String(length=10), nullable=False, server_default='live'))
    op.create_check_constraint('ck_assessment_audit_source', 'assessment_audit', "source IN ('live', 'tour')")


def downgrade() -> None:
    op.drop_constraint('ck_assessment_audit_source', 'assessment_audit', type_='check')
    op.drop_column('assessment_audit', 'source')
