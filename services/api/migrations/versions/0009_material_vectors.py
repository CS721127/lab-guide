"""学生可见章节的 pgvector 索引及按用户隔离的查询向量缓存。"""
from alembic import op
revision='0009'
down_revision='0008'
branch_labels=depends_on=None


def upgrade():
    op.execute('CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public')
    op.execute('''CREATE TABLE material_vectors (
        chunk_id text NOT NULL, model text NOT NULL, exercise_id varchar(64) NOT NULL,
        exercise_version varchar(32) NOT NULL, content_sha256 varchar(64) NOT NULL,
        metadata jsonb NOT NULL, embedding vector(512) NOT NULL,
        PRIMARY KEY(chunk_id,model), FOREIGN KEY(exercise_id,exercise_version)
        REFERENCES exercise_versions(exercise_id,version))''')
    op.execute('''CREATE TABLE query_vectors (owner_id uuid NOT NULL, query_sha256 varchar(64) NOT NULL,
        model text NOT NULL, embedding vector(512) NOT NULL, PRIMARY KEY(owner_id,query_sha256,model))''')
    op.execute('GRANT SELECT,INSERT ON material_vectors,query_vectors TO labguide_app')


def downgrade():
    op.execute('DROP TABLE query_vectors,material_vectors')
