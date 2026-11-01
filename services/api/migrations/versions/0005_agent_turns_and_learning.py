"""提示回合、可见轨迹与可纠正的学习事件。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0005'
down_revision='0004'
branch_labels=depends_on=None


def upgrade():
    op.create_table('agent_turns',
        sa.Column('id',sa.Uuid,primary_key=True),
        sa.Column('session_id',sa.Uuid,sa.ForeignKey('sessions.id',ondelete='CASCADE'),nullable=False),
        sa.Column('workspace_version_id',sa.Uuid,nullable=False),
        sa.Column('message',sa.Text,nullable=False),sa.Column('hint_level',sa.String(32),nullable=False),
        sa.Column('status',sa.String(20),nullable=False,server_default='queued'),
        sa.Column('attempt_id',sa.Uuid),sa.Column('lease_expires_at',sa.DateTime(timezone=True)),
        sa.Column('waiting_run_id',sa.Uuid,sa.ForeignKey('execution_runs.id',ondelete='SET NULL')),
        sa.Column('result',JSONB),sa.Column('trace',JSONB,nullable=False,server_default='[]'),
        sa.Column('error_code',sa.String(64)),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('finished_at',sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(['session_id','workspace_version_id'],['workspace_versions.session_id','workspace_versions.id']))
    op.create_table('learning_events',
        sa.Column('id',sa.Uuid,primary_key=True),sa.Column('owner_id',sa.Uuid,nullable=False),
        sa.Column('session_id',sa.Uuid,sa.ForeignKey('sessions.id',ondelete='CASCADE'),nullable=False),
        sa.Column('workspace_version_id',sa.Uuid),sa.Column('kind',sa.String(32),nullable=False),
        sa.Column('payload',JSONB,nullable=False),
        sa.Column('correction_of',sa.Uuid,sa.ForeignKey('learning_events.id',ondelete='SET NULL')),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.execute('GRANT SELECT, INSERT, UPDATE ON agent_turns TO labguide_app')
    op.execute('GRANT SELECT, INSERT ON learning_events TO labguide_app')


def downgrade():
    op.drop_table('learning_events')
    op.drop_table('agent_turns')
