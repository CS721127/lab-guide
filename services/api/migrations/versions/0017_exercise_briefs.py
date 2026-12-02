"""题目要点：按题目版本缓存模型整理的要求拆解，可由教师确认。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0017'
down_revision='0016'
branch_labels=depends_on=None


def upgrade():
    op.create_table('exercise_briefs',
        sa.Column('exercise_id',sa.String(64),primary_key=True),sa.Column('version',sa.String(32),primary_key=True),
        sa.Column('brief',JSONB,nullable=False),sa.Column('model',sa.String(128)),
        sa.Column('reviewed_by',sa.String(64)),sa.Column('reviewed_at',sa.DateTime(timezone=True)),
        sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(['exercise_id','version'],['exercise_versions.exercise_id','exercise_versions.version']))
    op.execute('GRANT SELECT,INSERT,UPDATE ON exercise_briefs TO labguide_app')


def downgrade():
    op.drop_table('exercise_briefs')
