"""Initial schema: anonymous interview feedback metadata.

Revision ID: 0001
Revises:
Create Date: 2026-09-07

The only table stores feedback metadata (question ID hash, category,
timestamp). No source material, generated question text, or request
payloads are ever persisted.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "interview_feedback",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("question_id", sa.String(length=24), nullable=False, index=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("interview_feedback")
