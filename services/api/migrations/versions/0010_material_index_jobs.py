"""发布后持久建立公开资料索引，独立worker处理。"""
from alembic import op
revision='0010'
down_revision='0009'
branch_labels=depends_on=None


def upgrade():
    op.execute('''CREATE TABLE material_index_jobs (
        id uuid PRIMARY KEY, exercise_id varchar(64) NOT NULL, exercise_version varchar(32) NOT NULL,
        model text NOT NULL, status varchar(16) NOT NULL DEFAULT 'queued', attempt integer NOT NULL DEFAULT 0,
        attempt_id uuid, request_namespace uuid NOT NULL, lease_expires_at timestamptz,
        indexed_chunks integer NOT NULL DEFAULT 0,total_chunks integer NOT NULL DEFAULT 0,error_code varchar(64),
        created_at timestamptz NOT NULL DEFAULT now(),finished_at timestamptz,
        UNIQUE(exercise_id,exercise_version,model),
        FOREIGN KEY(exercise_id,exercise_version) REFERENCES exercise_versions(exercise_id,version))''')
    op.execute('GRANT SELECT,INSERT,UPDATE ON material_index_jobs TO labguide_app')


def downgrade():op.execute('DROP TABLE material_index_jobs')
