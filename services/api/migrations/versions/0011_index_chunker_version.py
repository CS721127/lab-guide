"""切分算法版本进入任务身份，旧缓存不冒充新切分完成状态。"""
from alembic import op
revision='0011'
down_revision='0010'
branch_labels=depends_on=None


def upgrade():
    op.execute("ALTER TABLE material_index_jobs ADD COLUMN chunker_version varchar(32) NOT NULL DEFAULT 'legacy-section-v1'")
    op.execute('ALTER TABLE material_index_jobs DROP CONSTRAINT material_index_jobs_exercise_id_exercise_version_model_key')
    op.execute('ALTER TABLE material_index_jobs ADD CONSTRAINT material_index_jobs_scope UNIQUE(exercise_id,exercise_version,model,chunker_version)')
    op.execute("UPDATE material_index_jobs SET status='failed',error_code='index_format_upgraded',lease_expires_at=NULL,finished_at=now() WHERE status IN ('queued','running')")


def downgrade():
    raise RuntimeError('不同索引算法可能已有多个任务；回退前需显式合并，不自动删除记录。')
