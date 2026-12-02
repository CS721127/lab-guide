"""Agent 回合接口：接受意图后入队，不在请求内等待模型。"""
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Column, DateTime, String, Table, Text, Uuid, insert, select, text
from sqlalchemy.dialects.postgresql import JSONB

from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.learning import Owner, IntentKey, owned_session, perform_intent, intent_lock_id
from labguide_api.model_budget import daily_limit,today_usage
from labguide_api.tables import metadata,sessions
from labguide_api.project_context import latest_declaration

router=APIRouter(tags=['agent'])
turns=Table('agent_turns',metadata,
    Column('id',Uuid,primary_key=True),Column('session_id',Uuid),Column('workspace_version_id',Uuid),
    Column('message',Text),Column('origin',String(16)),Column('hint_level',String(32)),Column('status',String(20)),Column('project_context',JSONB),Column('allowed_providers',JSONB),
    Column('attempt_id',Uuid),Column('lease_expires_at',DateTime(timezone=True)),Column('waiting_run_id',Uuid),
    Column('result',JSONB),Column('trace',JSONB),Column('error_code',String(64)),
    Column('created_at',DateTime(timezone=True)),Column('finished_at',DateTime(timezone=True)))


class RequestHint(BaseModel):
    model_config=ConfigDict(extra='forbid')
    workspace_version_id:UUID
    # auto_review：运行后由界面发起的自动检查，学生无需输入问题。
    origin:Literal['question','auto_review']='question'
    message:str=Field('',max_length=2000)
    hint_level:Literal['conceptual','location','guided_next_step']='conceptual'
    expected_project_context_id:UUID|None=None
    allowed_providers:list[Literal['google','nvidia','groq']]=Field(default_factory=lambda:['nvidia'],min_length=1,max_length=3)

    @model_validator(mode='after')
    def fill_message(self):
        if self.origin=='auto_review':
            self.message=AUTO_REVIEW_MESSAGE
        elif not self.message.strip():
            raise ValueError('message is required for a question')
        return self


AUTO_REVIEW_MESSAGE='（自动检查）请根据题目要求和最新运行结果，找出我现在最需要先解决的问题。'


def turn_view(row,current_id):
    return jsonable_encoder({key:row[key] for key in ('id','session_id','workspace_version_id','message','origin',
        'hint_level','status','result','trace','error_code','created_at','finished_at','project_context','allowed_providers')} |
        {'is_current':row['workspace_version_id']==current_id})


def owned_turn(connection,identifier,owner):
    row=connection.execute(select(turns).join(sessions,turns.c.session_id==sessions.c.id).where(
        turns.c.id==identifier,sessions.c.owner_id==owner)).mappings().one_or_none()
    if row is None: raise APIError(404,'turn_not_found','Hint turn was not found.')
    return row


@router.get('/model/status')
def model_status(response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    from labguide_api.llm_gateway import status
    with app_engine().connect() as connection:
        return status(connection,owner)


@router.post('/sessions/{session_id}/agent-turns',status_code=202)
def request_hint(session_id:UUID,body:RequestHint,key:IntentKey,owner:Owner):
    with app_engine().connect() as connection: owned_session(connection,session_id,owner)
    def create(connection):
        connection.execute(text('SELECT pg_advisory_xact_lock(:key)'),
            {'key':intent_lock_id(owner,'hint-limit',UUID(int=0))})
        session=owned_session(connection,session_id,owner,lock=True)
        if session['current_workspace_version_id']!=body.workspace_version_id:
            raise APIError(409,'workspace_conflict','Use the current saved code version.')
        declaration=latest_declaration(connection,session_id)
        if (declaration['id'] if declaration else None)!=(str(body.expected_project_context_id) if body.expected_project_context_id else None):
            raise APIError(409,'project_context_conflict','Project context changed. Read the saved revision before asking.')
        from labguide_api.llm_gateway import eligible_specs
        if not eligible_specs(body.allowed_providers):
            raise APIError(503,'model_not_configured','No approved free provider is configured in the allowed pool.')
        active=connection.execute(select(turns.c.id).where(turns.c.session_id==session_id,
            turns.c.status.in_(('queued','running','waiting_tool')))).first()
        if active: raise APIError(409,'hint_in_progress','Wait for the current hint.')
        if body.origin=='auto_review' and connection.execute(select(turns.c.id).where(turns.c.session_id==session_id,
                turns.c.workspace_version_id==body.workspace_version_id,turns.c.origin=='auto_review',
                turns.c.status!='failed')).first():
            # 同一代码版本只自动检查一次，避免重复运行时反复消耗模型额度。
            raise APIError(409,'auto_review_done','This code version was already reviewed automatically.')
        if today_usage(connection)>=daily_limit():
            raise APIError(429,'model_budget_exhausted','Daily model request limit reached.')
        row=connection.execute(insert(turns).values(id=uuid4(),session_id=session_id,
            **body.model_dump(exclude={'expected_project_context_id'}),project_context=declaration).returning(turns)).mappings().one()
        return turn_view(row,body.workspace_version_id)
    result=perform_intent(owner,f'/sessions/{session_id}/agent-turns',key,body.model_dump(mode='json'),create)
    return JSONResponse(status_code=202,content=result,headers={'Cache-Control':'no-store'})


@router.get('/agent-turns/{turn_id}')
def get_turn(turn_id:UUID,response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        row=owned_turn(connection,turn_id,owner)
        session=owned_session(connection,row['session_id'],owner)
        return turn_view(row,session['current_workspace_version_id'])


@router.get('/sessions/{session_id}/hints')
def list_hints(session_id:UUID,response:Response,owner:Owner,limit:int=Query(20,ge=1,le=100)):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        session=owned_session(connection,session_id,owner)
        rows=connection.execute(select(turns).where(turns.c.session_id==session_id)
            .order_by(turns.c.created_at.desc(),turns.c.id.desc()).limit(limit)).mappings().all()
        return {'items':[turn_view(row,session['current_workspace_version_id']) for row in rows]}
