"""从已固定、学生可见的快照按章节检索；中文采用字词混合分词。"""
from collections import Counter
import math
import re

from fastapi import APIRouter, Query, Response

from labguide_api.database import app_engine
from labguide_api.learning import Owner, exercise_snapshot

router=APIRouter(tags=["materials"])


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
        lines=[]
        fenced=False
        def append():
            content='\n'.join(lines).strip()
            if content:
                chunks.append({'id':f"{snapshot['exercise_id']}@{snapshot['version']}:{material['id']}:{len(chunks)}",
                    'exercise_id':snapshot['exercise_id'], 'exercise_version':snapshot['version'],
                    'source_id':material['id'], 'version':material['version'], 'section':section,
                    'content':content, 'visibility':'student'})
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


def retrieve(connection, exercise_id, version, query, limit=4):
    # 先由不可变课程版本确定允许的数据集合，再检索，不从全库搜索后补过滤。
    snapshot=exercise_snapshot(connection,exercise_id,version)
    return search_chunks(chunks_from_snapshot(snapshot),query,limit)


@router.get('/exercises/{exercise_id}/versions/{version}/materials/search')
def search(exercise_id:str,version:str,response:Response,owner:Owner,
           q:str=Query(min_length=1,max_length=1000),limit:int=Query(4,ge=1,le=8)):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        return {'method':'bm25_zh_code','items':retrieve(connection,exercise_id,version,q,limit)}
