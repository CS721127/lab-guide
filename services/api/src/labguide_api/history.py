"""学习历史保存可检查事件；纠正通过新事件追加，不修改过去记录。"""
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL
from typing import Literal

from fastapi import APIRouter,Query,Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import Column,DateTime,String,Table,Uuid,func,insert,select,tuple_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.learning import Owner,IntentKey,owned_session,perform_intent
from labguide_api.tables import metadata,sessions,workspace_versions,execution_runs

router=APIRouter(tags=['history'])
events=Table('learning_events',metadata,Column('id',Uuid,primary_key=True),Column('owner_id',Uuid),
    Column('session_id',Uuid),Column('workspace_version_id',Uuid),Column('kind',String(32)),
    Column('payload',JSONB),Column('correction_of',Uuid),Column('created_at',DateTime(timezone=True)))


def record_observation(connection,session_id,workspace_id,kind,payload,identity):
    owner=connection.execute(select(sessions.c.owner_id).where(sessions.c.id==session_id)).scalar_one()
    connection.execute(pg_insert(events).values(id=uuid5(NAMESPACE_URL,'labguide-observation:'+identity),
        owner_id=owner,session_id=session_id,workspace_version_id=workspace_id,kind=kind,payload=payload).on_conflict_do_nothing())


class Feedback(BaseModel):
    model_config=ConfigDict(extra='forbid')
    message:str=Field(min_length=1,max_length=2000)
    correction_of:UUID|None=None
    category:Literal['learning_note','invalid_hint','wrong_citation','misdiagnosis']='learning_note'
    hint_id:UUID|None=None


def session_progress(connection,version_ids):
    """列表里区分各次练习：当前版本号、最后保存时间与当前版本最近一次公开运行结果。"""
    version_ids=[item for item in version_ids if item]
    if not version_ids: return {}
    versions=connection.execute(select(workspace_versions.c.id,workspace_versions.c.sequence,workspace_versions.c.created_at)
        .where(workspace_versions.c.id.in_(version_ids))).mappings().all()
    latest=connection.execute(select(execution_runs.c.workspace_version_id,execution_runs.c.status,execution_runs.c.outcome)
        .where(execution_runs.c.workspace_version_id.in_(version_ids),execution_runs.c.kind=='public')
        .order_by(execution_runs.c.created_at.desc())).mappings().all()
    outcomes={}
    for row in latest: outcomes.setdefault(row['workspace_version_id'],row['outcome'] or row['status'])
    return {row['id']:{'version_sequence':row['sequence'],'updated_at':row['created_at'],
        'latest_outcome':outcomes.get(row['id'])} for row in versions}


@router.get('/sessions')
def list_sessions(response:Response,owner:Owner,limit:int=Query(20,ge=1,le=100),before:UUID|None=None):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        query=select(sessions).where(sessions.c.owner_id==owner)
        if before:
            cursor=owned_session(connection,before,owner)
            query=query.where(tuple_(sessions.c.created_at,sessions.c.id)<(cursor['created_at'],cursor['id']))
        rows=connection.execute(query.order_by(sessions.c.created_at.desc(),sessions.c.id.desc()).limit(limit+1)).mappings().all()
        progress=session_progress(connection,[row['current_workspace_version_id'] for row in rows[:limit]])
        return jsonable_encoder({'items':[{**{key:row[key] for key in ('id','exercise_id','exercise_version','current_workspace_version_id','created_at')},
            **progress.get(row['current_workspace_version_id'],{})} for row in rows[:limit]],
            'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None})


@router.get('/sessions/{session_id}/history')
def history(session_id:UUID,response:Response,owner:Owner,limit:int=Query(20,ge=1,le=100),before:UUID|None=None):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        owned_session(connection,session_id,owner)
        query=select(events).where(events.c.session_id==session_id,events.c.owner_id==owner)
        if before:
            cursor=connection.execute(select(events).where(events.c.id==before,events.c.session_id==session_id,events.c.owner_id==owner)).mappings().one_or_none()
            if not cursor: raise APIError(404,'event_not_found','Event cursor was not found.')
            query=query.where(tuple_(events.c.created_at,events.c.id)<(cursor['created_at'],cursor['id']))
        rows=connection.execute(query.order_by(events.c.created_at.desc(),events.c.id.desc()).limit(limit+1)).mappings().all()
        return jsonable_encoder({'items':[dict(row) for row in rows[:limit]],
            'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None})


@router.post('/sessions/{session_id}/feedback',status_code=201)
def feedback(session_id:UUID,body:Feedback,key:IntentKey,owner:Owner):
    with app_engine().connect() as connection: owned_session(connection,session_id,owner)
    def create(connection):
        session=owned_session(connection,session_id,owner)
        workspace_id=session['current_workspace_version_id']
        if body.category!='learning_note':
            from labguide_api.agent_api import turns
            hint=connection.execute(select(turns.c.workspace_version_id).where(turns.c.id==body.hint_id,
                turns.c.session_id==session_id)).scalar_one_or_none()
            if hint is None:raise APIError(404,'turn_not_found','Hint was not found in this session.')
            workspace_id=hint
        elif body.hint_id:
            raise APIError(422,'invalid_request','A hint link requires a quality feedback category.')
        if body.correction_of:
            original=connection.execute(select(events.c.id).where(events.c.id==body.correction_of,
                events.c.owner_id==owner,events.c.session_id==session_id)).first()
            if not original: raise APIError(404,'event_not_found','Event was not found.')
        row=connection.execute(insert(events).values(id=uuid4(),owner_id=owner,session_id=session_id,
            workspace_version_id=workspace_id,kind='hint_feedback' if body.category!='learning_note' else 'correction' if body.correction_of else 'feedback',
            payload={'message':body.message,**({'category':body.category,'hint_id':str(body.hint_id)} if body.category!='learning_note' else {})},
            correction_of=body.correction_of).returning(events)).mappings().one()
        return jsonable_encoder(dict(row))
    result=perform_intent(owner,f'/sessions/{session_id}/feedback',key,body.model_dump(mode='json'),create)
    return JSONResponse(status_code=201,content=result,headers={'Cache-Control':'no-store'})


@router.get('/sessions/{session_id}/workspace-versions')
def workspace_history(session_id:UUID,response:Response,owner:Owner,limit:int=Query(20,ge=1,le=100),before:int|None=Query(None,ge=1)):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        owned_session(connection,session_id,owner)
        query=select(workspace_versions).where(workspace_versions.c.session_id==session_id)
        if before: query=query.where(workspace_versions.c.sequence<before)
        rows=connection.execute(query.order_by(workspace_versions.c.sequence.desc()).limit(limit+1)).mappings().all()
        return jsonable_encoder({'items':[dict(row) for row in rows[:limit]],
            'next_cursor':rows[limit-1]['sequence'] if len(rows)>limit else None})
