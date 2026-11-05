"""每次提示固定提交时的项目说明，不改写历史回合。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0013'
down_revision = '0012'
branch_labels = depends_on = None


def upgrade():
    op.add_column('agent_turns', sa.Column('project_context', JSONB))
    op.create_index('ix_learning_events_project_context', 'learning_events', ['session_id', 'created_at', 'id'],
                    postgresql_where=sa.text("kind = 'project_context'"))


def downgrade():
    op.drop_index('ix_learning_events_project_context', table_name='learning_events')
    op.drop_column('agent_turns', 'project_context')
