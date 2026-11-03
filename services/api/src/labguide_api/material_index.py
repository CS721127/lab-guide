"""发布后索引公开快照；外部失败可见，显式重试才创建新的模型请求命名空间。"""
import json
from uuid import uuid4,uuid5
from fastapi import APIRouter,Response
from sqlalchemy import Column,DateTime,Integer,String,Table,Text,Uuid,and_,func,or_,select,text,update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from labguide_api.database import app_engine
from labguide_api.embeddings import MODEL,embed_with_budget,vector_literal
from labguide_api.learning import LOCAL_OWNER_ID,Owner,canonical_hash,exercise_snapshot
from labguide_api.nvidia import ModelError
from labguide_api.retrieval import chunks_from_snapshot,CHUNKER_VERSION
from labguide_api.tables import metadata

router=APIRouter(tags=['materials'])
jobs=Table('material_index_jobs',metadata,Column('id',Uuid,primary_key=True),Column('exercise_id',String(64)),
    Column('exercise_version',String(32)),Column('model',Text),Column('status',String(16)),Column('attempt',Integer),
    Column('attempt_id',Uuid),Column('request_namespace',Uuid),Column('lease_expires_at',DateTime(timezone=True)),
    Column('indexed_chunks',Integer),Column('total_chunks',Integer),Column('error_code',String(64)),
    Column('created_at',DateTime(timezone=True)),Column('finished_at',DateTime(timezone=True)),Column('chunker_version',String(32)))


def enqueue_index(connection,exercise_id,version):
    identifier=uuid4()
    inserted=connection.execute(pg_insert(jobs).values(id=identifier,exercise_id=exercise_id,exercise_version=version,
        model=MODEL,chunker_version=CHUNKER_VERSION,request_namespace=identifier).on_conflict_do_nothing().returning(jobs.c.id)).scalar_one_or_none()
    return inserted or connection.execute(select(jobs.c.id).where(jobs.c.exercise_id==exercise_id,
        jobs.c.exercise_version==version,jobs.c.model==MODEL,jobs.c.chunker_version==CHUNKER_VERSION)).scalar_one()


def retry_index(connection,exercise_id,version):
    identifier=enqueue_index(connection,exercise_id,version)
    row=connection.execute(select(jobs).where(jobs.c.id==identifier).with_for_update()).mappings().one()
    state=index_status(connection,exercise_id,version)
    if row['status']=='failed' or state['status']=='incomplete':
        connection.execute(update(jobs).where(jobs.c.id==identifier).values(status='queued',attempt=0,
            request_namespace=uuid4(),attempt_id=None,lease_expires_at=None,error_code=None,finished_at=None))
    return identifier


def index_snapshot(exercise_id,version,*,progress=lambda indexed,total:None,request_namespace=None):
    with app_engine().connect() as connection:
        snapshot=exercise_snapshot(connection,exercise_id,version);chunks=chunks_from_snapshot(snapshot)
        existing=set(connection.execute(text('SELECT chunk_id FROM material_vectors WHERE exercise_id=:id AND exercise_version=:version AND model=:model'),
            {'id':exercise_id,'version':version,'model':MODEL}).scalars())
    if not chunks:raise ModelError('materials_empty')
    pending=[chunk for chunk in chunks if chunk['id'] not in existing]
    completed=len(chunks)-len(pending);progress(completed,len(chunks))
    for start in range(0,len(pending),16):
        batch=pending[start:start+16];progress(completed,len(chunks))
        digest=canonical_hash({'chunks':batch,'model':MODEL})
        identifier=uuid5(request_namespace or LOCAL_OWNER_ID,'embedding-passages:'+digest)
        result=embed_with_budget(LOCAL_OWNER_ID,[item['section']+'\n'+item['content'] for item in batch],'passage',identifier)
        # 收到外部结果后再次检查当前尝试仍有效，失去期限时不再写入。
        progress(completed,len(chunks))
        with app_engine().begin() as connection:
            for chunk,vector in zip(batch,result['vectors']):
                connection.execute(text('''INSERT INTO material_vectors(chunk_id,model,exercise_id,exercise_version,content_sha256,metadata,embedding)
                    VALUES(:id,:model,:exercise,:version,:sha,CAST(:metadata AS jsonb),CAST(:vector AS vector)) ON CONFLICT DO NOTHING'''),
                    {'id':chunk['id'],'model':MODEL,'exercise':exercise_id,'version':version,'sha':canonical_hash(chunk),
                     'metadata':json.dumps(chunk,ensure_ascii=False),'vector':vector_literal(vector)})
        completed+=len(batch);progress(completed,len(chunks))
    return {'exercise_id':exercise_id,'version':version,'indexed_chunks':len(chunks),'new_chunks':len(pending),'model':MODEL}


def process_index_one():
    with app_engine().begin() as connection:
        row=connection.execute(select(jobs).where(jobs.c.chunker_version==CHUNKER_VERSION,or_(jobs.c.status=='queued',and_(jobs.c.status=='running',
            jobs.c.lease_expires_at<func.clock_timestamp()))).order_by(jobs.c.created_at)
            .with_for_update(skip_locked=True).limit(1)).mappings().one_or_none()
        if row is None:return False
        if row['attempt']>=2:
            connection.execute(update(jobs).where(jobs.c.id==row['id']).values(status='failed',error_code='index_attempts_exhausted'))
            return True
        attempt=uuid4()
        connection.execute(update(jobs).where(jobs.c.id==row['id']).values(status='running',attempt=row['attempt']+1,
            attempt_id=attempt,lease_expires_at=func.clock_timestamp()+text("INTERVAL '120 seconds'")))
    def progress(indexed,total):
        with app_engine().begin() as connection:
            accepted=connection.execute(update(jobs).where(jobs.c.id==row['id'],jobs.c.attempt_id==attempt,
                jobs.c.status=='running',jobs.c.lease_expires_at>=func.clock_timestamp()).values(indexed_chunks=indexed,
                    total_chunks=total,lease_expires_at=func.clock_timestamp()+text("INTERVAL '120 seconds'"))).rowcount
        if not accepted:raise ModelError('index_lease_expired')
    try:
        index_snapshot(row['exercise_id'],row['exercise_version'],progress=progress,request_namespace=row['request_namespace'])
        values={'status':'finished','error_code':None}
    except ModelError as error:values={'status':'failed','error_code':error.code}
    except Exception:values={'status':'failed','error_code':'index_internal_error'}
    with app_engine().begin() as connection:
        connection.execute(update(jobs).where(jobs.c.id==row['id'],jobs.c.attempt_id==attempt,
            jobs.c.status=='running',jobs.c.lease_expires_at>=func.clock_timestamp()).values(**values,
                finished_at=func.now(),lease_expires_at=None))
    return True


def index_status(connection,exercise_id,version):
    snapshot=exercise_snapshot(connection,exercise_id,version)
    total=len(chunks_from_snapshot(snapshot))
    ids=[chunk['id'] for chunk in chunks_from_snapshot(snapshot)]
    count=connection.execute(text('SELECT count(*) FROM material_vectors WHERE exercise_id=:id AND exercise_version=:version AND model=:model AND chunk_id=ANY(:ids)'),
        {'id':exercise_id,'version':version,'model':MODEL,'ids':ids}).scalar_one()
    row=connection.execute(select(jobs).where(jobs.c.exercise_id==exercise_id,jobs.c.exercise_version==version,
        jobs.c.model==MODEL,jobs.c.chunker_version==CHUNKER_VERSION)).mappings().one_or_none()
    status=row['status'] if row else 'finished' if count==total and total else 'not_queued'
    if status=='finished' and count<total:status='incomplete'
    return {'status':status,'chunker_version':CHUNKER_VERSION,
        'indexed_chunks':count,'total_chunks':total,'error_code':row['error_code'] if row else None,'keyword_search_available':True}


@router.get('/exercises/{exercise_id}/versions/{version}/materials/index')
def get_index_status(exercise_id:str,version:str,response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:return index_status(connection,exercise_id,version)
