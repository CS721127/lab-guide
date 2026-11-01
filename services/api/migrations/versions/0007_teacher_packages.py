"""教师私有包、异步回归和源码审阅记录。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0007'
down_revision='0006'
branch_labels=depends_on=None


def upgrade():
    op.add_column('courses',sa.Column('owner_id',sa.Uuid,sa.ForeignKey('users.id')))
    op.create_table('course_packages',sa.Column('id',sa.Uuid,primary_key=True),
        sa.Column('owner_id',sa.Uuid,sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('course_id',sa.String(64),nullable=False),sa.Column('title',sa.Text,nullable=False),
        sa.Column('public_snapshot',JSONB,nullable=False),sa.Column('private_cases',JSONB,nullable=False),
        sa.Column('reference_code',sa.Text,nullable=False),sa.Column('content_sha256',sa.String(64),nullable=False),
        sa.Column('reviewed',sa.Boolean,nullable=False,server_default=sa.false()),
        sa.Column('status',sa.String(16),nullable=False,server_default='draft'),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_table('package_checks',sa.Column('id',sa.Uuid,primary_key=True),
        sa.Column('package_id',sa.Uuid,sa.ForeignKey('course_packages.id',ondelete='CASCADE'),nullable=False),
        sa.Column('status',sa.String(16),nullable=False,server_default='queued'),
        sa.Column('attempt',sa.Integer,nullable=False,server_default='0'),
        sa.Column('attempt_id',sa.Uuid),sa.Column('lease_expires_at',sa.DateTime(timezone=True)),
        sa.Column('result',JSONB),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_table('course_releases',sa.Column('course_id',sa.String(64),sa.ForeignKey('courses.id'),primary_key=True),
        sa.Column('exercise_id',sa.String(64),primary_key=True),sa.Column('active_version',sa.String(32),nullable=False))
    op.create_table('source_approvals',sa.Column('code_sha256',sa.String(64),primary_key=True),
        sa.Column('exercise_id',sa.String(64),primary_key=True),sa.Column('exercise_version',sa.String(32),primary_key=True),
        sa.Column('reviewed_by',sa.Uuid,sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.execute('GRANT SELECT, INSERT, UPDATE ON course_packages, package_checks, course_releases TO labguide_app')
    op.execute('GRANT SELECT, INSERT ON source_approvals TO labguide_app')


def downgrade():
    for table in ('source_approvals','course_releases','package_checks','course_packages'): op.drop_table(table)
    op.drop_column('courses','owner_id')
