"""Create the first course table and grant application data access.

Revision ID: 0001
Created: 2026-10-22
"""

from alembic import op
import sqlalchemy as sa


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON courses TO labguide_app")


def downgrade() -> None:
    op.drop_table("courses")
