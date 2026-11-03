"""只向课程维护者展示主动提交的提示质量反馈；普通学习说明不进入队列。"""
from typing import Literal
from uuid import UUID,uuid4
from fastapi import APIRouter,Query,Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import func,insert,or_,select,tuple_
from labguide_api.agent_api import turns
from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.history import events
from labguide_api.learning import IntentKey,perform_intent
from labguide_api.tables import courses,exercise_versions,sessions,workspace_versions,execution_runs
from labguide_api.teacher import Teacher

router=APIRouter(prefix='/teacher',tags=['teacher feedback'])


@router.get('/observations')
def observed_checks(teacher:Teacher,response:Response):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        columns=(execution_runs.c.exercise_id,execution_runs.c.exercise_version,execution_runs.c.kind,
                 execution_runs.c.status,execution_runs.c.outcome)
        rows=connection.execute(select(*columns,func.count().label('count')).join(exercise_versions,
            (exercise_versions.c.exercise_id==execution_runs.c.exercise_id)&
            (exercise_versions.c.version==execution_runs.c.exercise_version)).join(courses,courses.c.id==exercise_versions.c.course_id)
            .where(or_(courses.c.owner_id==teacher['id'],courses.c.owner_id.is_(None)))
            .group_by(*columns).order_by(*columns).limit(200)).mappings().all()
    return {'items':[dict(row) for row in rows],
        'scope':'按课程版本汇总执行记录，含本机合成开发会话和重复运行；不代表人数、诊断准确率或学习成效，不返回身份和私有测试细节。'}


def reports_for(teacher_id):
    return (select(events,sessions.c.exercise_id,sessions.c.exercise_version,workspace_versions.c.code_sha256)
        .join(sessions,events.c.session_id==sessions.c.id)
        .join(exercise_versions,(exercise_versions.c.exercise_id==sessions.c.exercise_id)&
              (exercise_versions.c.version==sessions.c.exercise_version))
        .join(courses,courses.c.id==exercise_versions.c.course_id)
        .join(workspace_versions,workspace_versions.c.id==events.c.workspace_version_id)
        .where(events.c.kind=='hint_feedback',or_(courses.c.owner_id==teacher_id,courses.c.owner_id.is_(None))))


@router.get('/feedback')
def list_feedback(teacher:Teacher,response:Response,limit:int=Query(20,ge=1,le=100),before:UUID|None=None):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        query=reports_for(teacher['id'])
        if before:
            cursor=connection.execute(query.where(events.c.id==before)).mappings().one_or_none()
            if cursor is None:raise APIError(404,'feedback_not_found','Feedback was not found.')
            query=query.where(tuple_(events.c.created_at,events.c.id)<(cursor['created_at'],cursor['id']))
        rows=connection.execute(query.order_by(events.c.created_at.desc(),events.c.id.desc()).limit(limit+1)).mappings().all()
        ids=[row['id'] for row in rows[:limit]]
        ranked=select(events.c.correction_of,events.c.payload,events.c.created_at,
            func.row_number().over(partition_by=events.c.correction_of,
                order_by=(events.c.created_at.desc(),events.c.id.desc())).label('position'))\
            .where(events.c.kind=='feedback_review',events.c.correction_of.in_(ids)).subquery()
        reviews=connection.execute(select(ranked).where(ranked.c.position==1)).mappings().all()
        latest={row['correction_of']:{**row['payload'],'created_at':row['created_at']} for row in reviews}
        hint_ids=[UUID(row['payload']['hint_id']) for row in rows[:limit]]
        hints={str(row['id']):row['result'] for row in connection.execute(select(turns.c.id,turns.c.result)
            .where(turns.c.id.in_(hint_ids))).mappings()}
        items=[{key:row[key] for key in ('id','workspace_version_id','exercise_id','exercise_version','code_sha256','created_at')}|
            {'message':row['payload']['message'],'category':row['payload']['category'],
             'hint':hints.get(row['payload']['hint_id']),'review':latest.get(row['id'])} for row in rows[:limit]]
    return jsonable_encoder({'items':items,'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None,
        'scope':'仅主动提交的提示质量反馈；系统课程由本机教师共同维护，不含普通学习说明或账户身份。'})


class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    disposition:Literal['confirmed','not_reproduced','needs_information']
    message:str=Field(min_length=1,max_length=2000)


@router.post('/feedback/{identifier}/reviews',status_code=201)
def review_feedback(identifier:UUID,body:Review,key:IntentKey,teacher:Teacher):
    with app_engine().connect() as connection:
        if connection.execute(reports_for(teacher['id']).where(events.c.id==identifier)).first() is None:
            raise APIError(404,'feedback_not_found','Feedback was not found in a course you maintain.')
    def create(connection):
        row=connection.execute(reports_for(teacher['id']).where(events.c.id==identifier)).mappings().one_or_none()
        if row is None:raise APIError(404,'feedback_not_found','Feedback was not found in a course you maintain.')
        value=connection.execute(insert(events).values(id=uuid4(),owner_id=row['owner_id'],session_id=row['session_id'],
            workspace_version_id=row['workspace_version_id'],kind='feedback_review',correction_of=identifier,
            payload={**body.model_dump(),'reviewed_by':str(teacher['id'])}).returning(events.c.id,events.c.payload)).mappings().one()
        return jsonable_encoder(dict(value))
    result=perform_intent(teacher['id'],f'/teacher/feedback/{identifier}/reviews',key,body.model_dump(),create)
    return JSONResponse(status_code=201,content=result,headers={'Cache-Control':'no-store'})
