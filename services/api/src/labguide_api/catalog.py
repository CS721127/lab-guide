"""学生目录只来源于已发布快照；活动指针回滚不会改变已有会话。"""
from uuid import UUID
from fastapi import APIRouter,Response
from sqlalchemy import or_,select
from labguide_api.database import app_engine
from labguide_api.learning import Owner,owned_session
from labguide_api.tables import exercise_versions,courses,execution_runs
from labguide_api.teacher import releases

router=APIRouter(tags=['catalog'])


def active_exercises(connection):
    rows=connection.execute(select(exercise_versions,courses.c.title.label('course_title'))
        .join(courses,courses.c.id==exercise_versions.c.course_id)
        .outerjoin(releases,(releases.c.course_id==exercise_versions.c.course_id)&(releases.c.exercise_id==exercise_versions.c.exercise_id))
        .where(or_(releases.c.active_version.is_(None),releases.c.active_version==exercise_versions.c.version))
        .order_by(exercise_versions.c.exercise_id,exercise_versions.c.version).limit(100)).mappings().all()
    return [{'exercise_id':row['exercise_id'],'version':row['version'],'title':row['snapshot']['title'],
             'course_id':row['course_id'],'course_title':row['course_title']} for row in rows]


@router.get('/exercises')
def catalog(response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection: return {'items':active_exercises(connection)}


@router.get('/sessions/{identifier}/recommendations')
def recommendations(identifier:UUID,response:Response,owner:Owner):
    response.headers['Cache-Control']='no-store'
    with app_engine().connect() as connection:
        session=owned_session(connection,identifier,owner)
        verified=connection.execute(select(execution_runs.c.id).where(execution_runs.c.session_id==identifier,
            execution_runs.c.workspace_version_id==session['current_workspace_version_id'],execution_runs.c.kind=='verification',
            execution_runs.c.status=='finished',execution_runs.c.outcome=='passed')).first()
        if not verified: return {'items':[],'reason':'当前保存版本通过独立验收后，再选择迁移练习。'}
        items=[row for row in active_exercises(connection) if row['exercise_id']!=session['exercise_id']]
        return {'items':items[:5],'reason':'这些是已发布练习，供你自主选择；推荐不代表已经掌握某项能力。' if items else '目前没有其他已发布练习。'}
