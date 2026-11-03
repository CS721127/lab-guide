"""学生目录只来源于已发布快照；活动指针回滚不会改变已有会话。"""
from uuid import UUID
from fastapi import APIRouter,Response
from sqlalchemy import or_,select
from labguide_api.database import app_engine
from labguide_api.learning import Owner,owned_session
from labguide_api.tables import exercise_versions,courses,execution_runs,sessions
from labguide_api.concepts import concept_map
from labguide_api.teacher import releases

router=APIRouter(tags=['catalog'])


def active_exercises(connection):
    concepts=concept_map(connection)
    rows=connection.execute(select(exercise_versions,courses.c.title.label('course_title'))
        .join(courses,courses.c.id==exercise_versions.c.course_id)
        .outerjoin(releases,(releases.c.course_id==exercise_versions.c.course_id)&(releases.c.exercise_id==exercise_versions.c.exercise_id))
        .where(or_(releases.c.active_version.is_(None),releases.c.active_version==exercise_versions.c.version))
        .order_by(exercise_versions.c.exercise_id,exercise_versions.c.version).limit(100)).mappings().all()
    return [{'exercise_id':row['exercise_id'],'version':row['version'],'title':row['snapshot']['title'],
             'course_id':row['course_id'],'course_title':row['course_title'],
             'concepts':concepts.get((row['exercise_id'],row['version']),[])} for row in rows]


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
        current=concept_map(connection).get((session['exercise_id'],session['exercise_version']),[])
        identifiers={item['id'] for item in current}
        completed=set(connection.execute(select(sessions.c.exercise_id).join(execution_runs,execution_runs.c.session_id==sessions.c.id)
            .where(sessions.c.owner_id==owner,execution_runs.c.kind=='verification',execution_runs.c.status=='finished',
                   execution_runs.c.outcome=='passed')).scalars())
        items=[]
        for row in active_exercises(connection):
            shared=[item for item in row['concepts'] if item['id'] in identifiers]
            if row['exercise_id']!=session['exercise_id'] and shared:
                items.append({**row,'shared_concepts':shared,'previously_verified':row['exercise_id'] in completed,
                    'recommendation_reason':'共同练习：'+'、'.join(item['title'] for item in shared)})
        items.sort(key=lambda item:(item['previously_verified'],-len(item['shared_concepts']),item['exercise_id']))
        return {'items':items[:5],'reason':'按人工共同概念推荐已发布练习，优先未验收过的题目；不代表能力或掌握判断。' if items else '目前没有带共同概念的其他已发布练习。'}
