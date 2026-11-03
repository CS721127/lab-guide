"""NVIDIA文本向量；只嵌入学生公开快照，所有请求共用项目开发预算。"""
from hashlib import sha256
import json
import math
import time
from uuid import UUID,uuid5

from sqlalchemy import text
from labguide_api.database import app_engine
from labguide_api.model_budget import reserved_call
from labguide_api.nvidia import ModelError,model_settings,require_free_model

MODEL='nvidia/nemotron-3.5-embed-1b'
DIMENSIONS=512
ENDPOINT='https://integrate.api.nvidia.com/v1/embeddings'


def vector_literal(vector):
    if len(vector)!=DIMENSIONS or any(type(value) not in (int,float) or not math.isfinite(value) for value in vector):
        raise ModelError('embedding_invalid_response')
    return json.dumps(vector,separators=(',',':'),allow_nan=False)


def embed(texts,kind,*,transport=None):
    require_free_model(MODEL,'embedding',ENDPOINT)
    if kind not in ('query','passage') or not 1<=len(texts)<=16 or any(not isinstance(item,str) or len(item)>8000 for item in texts):
        raise ModelError('embedding_input_budget_exceeded')
    settings=model_settings()
    if not settings['api_key']: raise ModelError('model_not_configured')
    started=time.monotonic()
    payload={'model':MODEL,'input':texts,'input_type':kind,'modality':'text','dimensions':DIMENSIONS,
             'encoding_format':'float','truncate':'NONE'}
    try:
        from labguide_api.provider_http import provider_json
        data=provider_json(ENDPOINT,payload,settings['api_key'],transport=transport,timeout_seconds=45,
            response_limit=1048576,unavailable_code='embedding_unavailable',large_code='embedding_response_too_large')
        rows=sorted(data['data'],key=lambda item:item['index'])
        if [row['index'] for row in rows]!=list(range(len(texts))): raise ValueError()
        vectors=[row['embedding'] for row in rows]
        for vector in vectors: vector_literal(vector)
        return {'vectors':vectors,'model':MODEL,'duration_ms':round((time.monotonic()-started)*1000),
                'usage':{key:value for key,value in data.get('usage',{}).items() if key in ('prompt_tokens','total_tokens') and type(value) is int}}
    except (ValueError,KeyError,TypeError): raise ModelError('embedding_invalid_response') from None


def embed_with_budget(owner,texts,kind,request_id):
    return reserved_call(owner,{'operation':'embedding','texts':texts,'kind':kind,'model':MODEL,'dimensions':DIMENSIONS},
        MODEL,lambda:embed(texts,kind),request_id=request_id)


def prepare_query(owner,query):
    digest=sha256(query.encode()).hexdigest()
    with app_engine().connect() as connection:
        found=connection.execute(text('SELECT 1 FROM query_vectors WHERE owner_id=:owner AND query_sha256=:sha AND model=:model'),
            {'owner':owner,'sha':digest,'model':MODEL}).first()
    if found: return
    result=embed_with_budget(owner,[query],'query',uuid5(owner,'embedding-query:'+MODEL+':'+digest))
    with app_engine().begin() as connection:
        connection.execute(text('''INSERT INTO query_vectors(owner_id,query_sha256,model,embedding)
            VALUES(:owner,:sha,:model,CAST(:vector AS vector)) ON CONFLICT DO NOTHING'''),
            {'owner':owner,'sha':digest,'model':MODEL,'vector':vector_literal(result['vectors'][0])})


def semantic_search(connection,owner,exercise_id,version,query,limit,*,allowed_ids=None):
    # 使用精确搜索。课程很小，无需近似索引；SQL 权限集合在距离排序前固定。
    if allowed_ids is not None and not allowed_ids:return []
    scope='' if allowed_ids is None else ' AND d.chunk_id=ANY(:allowed_ids)'
    rows=connection.execute(text('''SELECT d.metadata,1-(d.embedding <=> q.embedding) AS similarity
        FROM material_vectors d JOIN query_vectors q ON q.owner_id=:owner AND q.query_sha256=:sha AND q.model=d.model
        WHERE d.exercise_id=:exercise AND d.exercise_version=:version AND d.model=:model'''+scope+'''
        ORDER BY d.embedding <=> q.embedding,d.chunk_id LIMIT :limit'''),
        {'owner':owner,'sha':sha256(query.encode()).hexdigest(),'exercise':exercise_id,'version':version,
         'model':MODEL,'limit':limit,'allowed_ids':allowed_ids}).mappings().all()
    return [{**row['metadata'],'score':round(float(row['similarity']),5),'retrieval_method':'nvidia_pgvector'} for row in rows if row['similarity'] is not None and row['similarity']>0]
