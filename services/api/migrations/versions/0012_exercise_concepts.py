"""公开练习版本与人工概念的关系，应用无修改或删除权限。"""
from alembic import op
import sqlalchemy as sa
revision='0012'
down_revision='0011'
branch_labels=depends_on=None


def upgrade():
    op.create_table('exercise_concepts',sa.Column('exercise_id',sa.String(64),primary_key=True),
        sa.Column('exercise_version',sa.String(32),primary_key=True),sa.Column('concept_id',sa.String(64),primary_key=True),
        sa.ForeignKeyConstraint(['exercise_id','exercise_version'],['exercise_versions.exercise_id','exercise_versions.version'],ondelete='CASCADE'),
        sa.CheckConstraint("concept_id IN ('file_io','eof_handling','error_handling','edge_cases','byte_counting','text_encoding')"))
    op.execute('GRANT SELECT,INSERT ON exercise_concepts TO labguide_app')


def downgrade():op.drop_table('exercise_concepts')
