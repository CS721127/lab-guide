"""本地网关逻辑请求、服务商共享配额与持久健康状态。"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0014'
down_revision='0013'
branch_labels=depends_on=None


def upgrade():
    op.add_column('model_requests',sa.Column('provider',sa.String(16),nullable=False,server_default='nvidia'))
    op.add_column('model_requests',sa.Column('reserved_tokens',sa.Integer,nullable=False,server_default='0'))
    op.create_index('ix_model_requests_provider_created','model_requests',['provider','created_at'])
    op.create_table('gateway_calls',sa.Column('id',sa.Uuid,primary_key=True),sa.Column('owner_id',sa.Uuid,nullable=False),
        sa.Column('request_sha256',sa.String(64),nullable=False),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('response',JSONB),sa.Column('error_code',sa.String(64)),
        sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False))
    op.create_table('provider_health',sa.Column('provider',sa.String(16),primary_key=True),
        sa.Column('cooldown_until',sa.DateTime(timezone=True)),sa.Column('blocked_reason',sa.String(64)),
        sa.Column('latency_ms',sa.Integer),sa.Column('updated_at',sa.DateTime(timezone=True),server_default=sa.func.now()))
    op.add_column('agent_turns',sa.Column('allowed_providers',JSONB,nullable=False,server_default='["nvidia"]'))
    op.execute('GRANT SELECT,INSERT,UPDATE ON gateway_calls,provider_health TO labguide_app')


def downgrade():
    op.drop_column('agent_turns','allowed_providers')
    op.drop_table('provider_health')
    op.drop_table('gateway_calls')
    op.drop_index('ix_model_requests_provider_created',table_name='model_requests')
    op.drop_column('model_requests','reserved_tokens')
    op.drop_column('model_requests','provider')
