"""从已固定、学生可见的快照按章节检索；中文采用字词混合分词。"""
from collections import Counter
from hashlib import sha256
import math
import re
import os
from dotenv import dotenv_values
from sqlalchemy import text

from fastapi import APIRouter, Query, Response

from labguide_api.database import app_engine,ROOT
from labguide_api.nvidia import ModelError
from labguide_api.learning import Owner, exercise_snapshot

router=APIRouter(tags=["materials"])
CHUNKER_VERSION='section-window-v2'


def tokens(value):
    parts=re.findall(r"[a-z_][a-z0-9_]*|[\u4e00-\u9fff]+", value.lower())
    output=[]
    for part in parts:
        if '\u4e00' <= part[0] <= '\u9fff':
            output.extend(char for char in part if char not in '的了是在和也我你要有与')
            output.extend(part[index:index+2] for index in range(len(part)-1))
        else:
            output.append(part)
    return output


def chunks_from_snapshot(snapshot):
    chunks=[]
    for material in snapshot['materials']:
        section=material['id']
        section_index=0
        lines=[]
        fenced=False
        def append():
            nonlocal section_index
            content='\n'.join(lines).strip()
            if content:
                section_index+=1
                fingerprint=sha256((section+'\0'+content).encode()).hexdigest()[:16]
                start=0
                while start<len(content):
                    end=min(start+6000,len(content))
                    if end<len(content):
                        boundary=content.rfind('\n',start+3000,end)
                        if boundary>start:end=boundary+1
                    split=len(content)>6000
                    anchor=f'{CHUNKER_VERSION}:{section_index}:{fingerprint}:{start}-{end}'
                    label=section[:256]+('…' if len(section)>256 else '')
                    item={'id':f"{snapshot['exercise_id']}@{snapshot['version']}:{material['id']}:{anchor}",
                    'exercise_id':snapshot['exercise_id'], 'exercise_version':snapshot['version'],
                    'source_id':material['id'], 'version':material['version'], 'section':label,
                    'content':content[start:end], 'visibility':'student'}
                    if split:item.update(char_start=start,char_end=end,section=label+f' · 正文{start+1}–{end}')
                    chunks.append(item)
                    if end==len(content):break
                    start=end-200
        for line in material['content'].splitlines():
            if line.strip().startswith('```'):
                fenced=not fenced
            if not fenced and re.match(r'^#{1,3} ',line):
                append()
                section=line.lstrip('# ').strip()
                lines=[]
            else:
                lines.append(line)
        append()
    return chunks


def search_chunks(chunks, query, limit=4):
    query_tokens=set(tokens(query))
    documents=[Counter(tokens(item['section']+' '+item['content'])) for item in chunks]
    if not documents or not query_tokens:
        return []
    average=sum(sum(item.values()) for item in documents)/len(documents) or 1
    scores=[]
    for item, counts in zip(chunks,documents):
        score=0.0
        size=sum(counts.values())
        for token in query_tokens:
            frequency=counts[token]
            if frequency:
                matches=sum(token in document for document in documents)
                idf=math.log(1+(len(documents)-matches+0.5)/(matches+0.5))
                score+=idf*frequency*2.2/(frequency+1.2*(0.25+0.75*size/average))
        if score>0:
            scores.append({**item,'score':round(score,5)})
    return sorted(scores,key=lambda item:(-item['score'],item['id']))[:limit]


def retrieval_mode():
    local=dotenv_values(ROOT/'.env',interpolate=False)
    return os.environ.get('LABGUIDE_RETRIEVAL_MODE',local.get('LABGUIDE_RETRIEVAL_MODE') or 'hybrid')


def prepare_retrieval(owner,exercise_id,version,query):
    if retrieval_mode()!='hybrid': return 'bm25_configured'
    from labguide_api.embeddings import MODEL,prepare_query
    with app_engine().connect() as connection:
        snapshot=exercise_snapshot(connection,exercise_id,version)
        ids=[item['id'] for item in chunks_from_snapshot(snapshot)]
        available=connection.execute(text('SELECT 1 FROM material_vectors WHERE exercise_id=:id AND exercise_version=:version AND model=:model AND chunk_id=ANY(:ids) LIMIT 1'),
            {'id':exercise_id,'version':version,'model':MODEL,'ids':ids}).first()
    if not available: return 'bm25_no_vector_index'
    try: prepare_query(owner,query)
    except ModelError as error: return 'bm25_fallback:'+error.code
    return 'hybrid_nvidia_pgvector'


def retrieve(connection, exercise_id, version, query, limit=4,*,owner=None):
    # 先由不可变课程版本确定允许的数据集合，再检索，不从全库搜索后补过滤。
    snapshot=exercise_snapshot(connection,exercise_id,version)
    chunks=chunks_from_snapshot(snapshot)
    lexical=search_chunks(chunks,query,limit)
    if owner is None or retrieval_mode()!='hybrid': return lexical
    from labguide_api.embeddings import semantic_search
    semantic=semantic_search(connection,owner,exercise_id,version,query,limit,allowed_ids=[item['id'] for item in chunks])
    if not semantic: return [{**item,'retrieval_method':'bm25_zh_code'} for item in lexical]
    # 倒数排名融合；不把 BM25 分数和余弦相似度当成同一种数值相加。
    combined={}; scores={}
    for ranked in (lexical,semantic):
        for rank,item in enumerate(ranked,1):
            combined[item['id']]=item;scores[item['id']]=scores.get(item['id'],0)+1/(60+rank)
    return [{**combined[key],'score':round(scores[key],6),'retrieval_method':'hybrid_rrf'}
            for key in sorted(scores,key=lambda key:(-scores[key],key))[:limit]]


@router.get('/exercises/{exercise_id}/versions/{version}/materials/search')
def search(exercise_id:str,version:str,response:Response,owner:Owner,
           q:str=Query(min_length=1,max_length=1000),limit:int=Query(4,ge=1,le=8)):
    response.headers['Cache-Control']='no-store'
    method=prepare_retrieval(owner,exercise_id,version,q)
    with app_engine().connect() as connection:
        return {'method':method,'items':retrieve(connection,exercise_id,version,q,limit,owner=owner)}
