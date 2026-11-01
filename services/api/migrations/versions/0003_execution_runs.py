"""执行任务、领取期限与尝试编号。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade():
    op.create_table("execution_runs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("session_id", sa.Uuid, sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_version_id", sa.Uuid, nullable=False),
        sa.Column("code_sha256", sa.String(64), nullable=False),
        sa.Column("exercise_id", sa.String(64), nullable=False),
        sa.Column("exercise_version", sa.String(32), nullable=False),
        sa.Column("suite_version", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("outcome", sa.String(32)),
        sa.Column("attempt", sa.Integer, nullable=False, server_default="0"),
        sa.Column("attempt_id", sa.Uuid),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("cancel_requested", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("result", JSONB),
        sa.Column("error_code", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["session_id", "workspace_version_id"],
                                ["workspace_versions.session_id", "workspace_versions.id"]),
        sa.CheckConstraint("kind IN ('public', 'verification')"),
        sa.CheckConstraint("status IN ('queued','running','finished','failed','cancelled')"),
    )
    op.create_index("ix_runs_claim", "execution_runs", ["status", "created_at"])
    op.execute("CREATE UNIQUE INDEX uq_active_run ON execution_runs (session_id, workspace_version_id, kind) WHERE status IN ('queued','running')")
    op.execute("GRANT SELECT, INSERT, UPDATE ON execution_runs TO labguide_app")


def downgrade():
    op.drop_table("execution_runs")
