"""区分学生提问与运行后的 AI 自动检查。"""
from alembic import op
import sqlalchemy as sa
revision='0015'
down_revision='0014'
branch_labels=depends_on=None


def upgrade():
    op.add_column('agent_turns',sa.Column('origin',sa.String(16),nullable=False,server_default='question'))
    op.create_check_constraint('ck_agent_turns_origin','agent_turns',"origin IN ('question','auto_review')")


def downgrade():
    op.drop_constraint('ck_agent_turns_origin','agent_turns')
    op.drop_column('agent_turns','origin')
