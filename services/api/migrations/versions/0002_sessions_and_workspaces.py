"""Persist exercise snapshots, learner sessions, source versions and request intents."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exercise_versions",
        sa.Column("exercise_id", sa.String(64), primary_key=True),
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("owner_id", sa.Uuid, nullable=False),
        sa.Column("exercise_id", sa.String(64), nullable=False),
        sa.Column("exercise_version", sa.String(32), nullable=False),
        sa.Column("current_workspace_version_id", sa.Uuid),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["exercise_id", "exercise_version"],
                                ["exercise_versions.exercise_id", "exercise_versions.version"]),
    )
    op.create_index("ix_sessions_owner", "sessions", ["owner_id"])
    op.create_table(
        "workspace_versions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("session_id", sa.Uuid, sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer, nullable=False),
        sa.Column("code", sa.Text, nullable=False),
        sa.Column("code_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("session_id", "sequence", name="uq_workspace_sequence"),
        sa.UniqueConstraint("session_id", "id", name="uq_workspace_membership"),
        sa.CheckConstraint("sequence > 0", name="ck_workspace_sequence"),
        sa.CheckConstraint("octet_length(code) <= 65536", name="ck_workspace_size"),
    )
    op.create_foreign_key(
        "fk_session_current_workspace", "sessions", "workspace_versions",
        ["id", "current_workspace_version_id"], ["session_id", "id"],
        deferrable=True, initially="DEFERRED",
    )
    op.create_table(
        "request_intents",
        sa.Column("owner_id", sa.Uuid, primary_key=True),
        sa.Column("operation", sa.String(128), primary_key=True),
        sa.Column("key", sa.Uuid, primary_key=True),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("response_body", JSONB),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute("GRANT SELECT ON exercise_versions TO labguide_app")
    op.execute("GRANT SELECT, INSERT ON sessions, workspace_versions TO labguide_app")
    op.execute("GRANT UPDATE (current_workspace_version_id) ON sessions TO labguide_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON request_intents TO labguide_app")


def downgrade() -> None:
    op.drop_table("request_intents")
    op.drop_constraint("fk_session_current_workspace", "sessions", type_="foreignkey")
    op.drop_table("workspace_versions")
    op.drop_index("ix_sessions_owner", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("exercise_versions")
