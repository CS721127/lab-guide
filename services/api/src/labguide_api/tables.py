"""SQLAlchemy Core query shapes. Alembic owns schema creation and constraints."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


metadata = sa.MetaData()
courses = sa.Table("courses", metadata,
    sa.Column("id", sa.String(64), primary_key=True), sa.Column("title", sa.Text), sa.Column("owner_id", sa.Uuid))
exercise_versions = sa.Table("exercise_versions", metadata,
    sa.Column("exercise_id", sa.String(64), primary_key=True),
    sa.Column("version", sa.String(32), primary_key=True),
    sa.Column("course_id", sa.String(64)), sa.Column("snapshot", JSONB),
    sa.Column("content_sha256", sa.String(64)))
sessions = sa.Table("sessions", metadata,
    sa.Column("id", sa.Uuid, primary_key=True), sa.Column("owner_id", sa.Uuid),
    sa.Column("exercise_id", sa.String(64)), sa.Column("exercise_version", sa.String(32)),
    sa.Column("current_workspace_version_id", sa.Uuid),
    sa.Column("created_at", sa.DateTime(timezone=True)))
workspace_versions = sa.Table("workspace_versions", metadata,
    sa.Column("id", sa.Uuid, primary_key=True), sa.Column("session_id", sa.Uuid),
    sa.Column("sequence", sa.Integer), sa.Column("code", sa.Text),
    sa.Column("code_sha256", sa.String(64)), sa.Column("created_at", sa.DateTime(timezone=True)))
request_intents = sa.Table("request_intents", metadata,
    sa.Column("owner_id", sa.Uuid, primary_key=True),
    sa.Column("operation", sa.String(128), primary_key=True),
    sa.Column("key", sa.Uuid, primary_key=True),
    sa.Column("request_sha256", sa.String(64)), sa.Column("response_body", JSONB))

execution_runs = sa.Table("execution_runs", metadata,
    sa.Column("id", sa.Uuid, primary_key=True), sa.Column("session_id", sa.Uuid),
    sa.Column("workspace_version_id", sa.Uuid), sa.Column("code_sha256", sa.String(64)),
    sa.Column("exercise_id", sa.String(64)), sa.Column("exercise_version", sa.String(32)),
    sa.Column("suite_version", sa.String(64)), sa.Column("kind", sa.String(16)),
    sa.Column("status", sa.String(16)), sa.Column("outcome", sa.String(32)),
    sa.Column("attempt", sa.Integer), sa.Column("attempt_id", sa.Uuid),
    sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
    sa.Column("cancel_requested", sa.Boolean), sa.Column("result", JSONB),
    sa.Column("error_code", sa.String(64)), sa.Column("created_at", sa.DateTime(timezone=True)),
    sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("finished_at", sa.DateTime(timezone=True)),
    sa.Column("toolchain_id", sa.String(32)))
