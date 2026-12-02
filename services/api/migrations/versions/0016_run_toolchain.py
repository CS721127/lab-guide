"""记录每次运行使用的编译工具链；旧记录为空，表示当时的默认 GCC 16.2 · C17。"""
from alembic import op
import sqlalchemy as sa
revision='0016'
down_revision='0015'
branch_labels=depends_on=None


def upgrade():
    op.add_column('execution_runs',sa.Column('toolchain_id',sa.String(32)))


def downgrade():
    op.drop_column('execution_runs','toolchain_id')
