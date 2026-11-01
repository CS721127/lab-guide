"""发布只允许新增不可变题目版本，不授予修改历史版本权限。"""
from alembic import op
revision='0008'
down_revision='0007'
branch_labels=depends_on=None
def upgrade(): op.execute('GRANT INSERT ON exercise_versions TO labguide_app')
def downgrade(): op.execute('REVOKE INSERT ON exercise_versions FROM labguide_app')
