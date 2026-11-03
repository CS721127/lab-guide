"""人工课程概念与不可变练习版本的关系，不推断学习者能力。"""
from typing import Literal
from sqlalchemy import Column,String,Table,select,func
from sqlalchemy.dialects.postgresql import insert
from labguide_api.tables import metadata

ConceptId=Literal['file_io','eof_handling','error_handling','edge_cases','byte_counting','text_encoding']
CONCEPT_TITLES={'file_io':'文件读取','eof_handling':'EOF与结束状态','error_handling':'错误处理',
    'edge_cases':'边界条件','byte_counting':'按字节计数','text_encoding':'文本编码'}
links=Table('exercise_concepts',metadata,Column('exercise_id',String(64),primary_key=True),
    Column('exercise_version',String(32),primary_key=True),Column('concept_id',String(64),primary_key=True))


def bind_concepts(connection,exercise_id,version,identifiers):
    desired=set(identifiers)
    if not desired:return  # 兼容无标签的旧课程包，不擦除迁移时补充的关联。
    if not desired.issubset(CONCEPT_TITLES):raise ValueError('Unknown course concept')
    connection.execute(select(func.pg_advisory_xact_lock(35423706)))
    existing=set(connection.execute(select(links.c.concept_id).where(links.c.exercise_id==exercise_id,
        links.c.exercise_version==version)).scalars())
    if existing and existing!=desired:raise ValueError('Published concept links are frozen; use a new exercise version.')
    for concept in sorted(desired):
        connection.execute(insert(links).values(exercise_id=exercise_id,exercise_version=version,
            concept_id=concept).on_conflict_do_nothing())


def concept_map(connection):
    result={}
    for row in connection.execute(select(links)).mappings():
        result.setdefault((row['exercise_id'],row['exercise_version']),[]).append(
            {'id':row['concept_id'],'title':CONCEPT_TITLES[row['concept_id']]})
    return {key:sorted(values,key=lambda item:item['id']) for key,values in result.items()}
