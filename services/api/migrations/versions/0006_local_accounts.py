"""本地学生/教师账户与有期限的登录令牌。"""
from alembic import op
import sqlalchemy as sa
revision='0006'
down_revision='0005'
branch_labels=depends_on=None


def upgrade():
    op.create_table('users',sa.Column('id',sa.Uuid,primary_key=True),sa.Column('username',sa.String(40),unique=True,nullable=False),
        sa.Column('password_hash',sa.Text,nullable=False),sa.Column('role',sa.String(16),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("role IN ('student','teacher')"))
    op.create_table('auth_sessions',sa.Column('token_hash',sa.String(64),primary_key=True),
        sa.Column('user_id',sa.Uuid,sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False))
    op.create_table('auth_attempts',sa.Column('bucket',sa.String(80),primary_key=True),
        sa.Column('window_started',sa.DateTime(timezone=True),nullable=False),sa.Column('attempts',sa.Integer,nullable=False))
    op.execute('GRANT SELECT, INSERT ON users TO labguide_app')
    op.execute('GRANT SELECT, INSERT, DELETE ON auth_sessions TO labguide_app')
    op.execute('GRANT SELECT, INSERT, UPDATE ON auth_attempts TO labguide_app')


def downgrade():
    op.drop_table('auth_attempts');op.drop_table('auth_sessions');op.drop_table('users')
