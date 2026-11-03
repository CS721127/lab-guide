from uuid import uuid4
from sqlalchemy import insert,delete,text

from test_learning import learner,start,request,course
from labguide_api.agent_api import turns
from labguide_api.auth import teacher_principal
from labguide_api.tables import request_intents,courses,exercise_versions,sessions
from labguide_api.learning import canonical_hash
from labguide_api.main import app


def test_hint_feedback_requires_same_session_and_private_notes_stay_private(learner):
    first,second=start(),start();_,admin=learner;identifier=uuid4()
    with admin.begin() as connection:
        connection.execute(insert(turns).values(id=identifier,session_id=first['id'],
            workspace_version_id=first['workspace']['id'],message='synthetic',hint_level='conceptual',status='finished',
            result={'message':'合成提示','sources':[],'kind':'clarification','hypothesis':True}))
    body={'message':'引用没有支持这段结论。','category':'wrong_citation','hint_id':str(identifier)}
    assert request('POST',f"/sessions/{second['id']}/feedback",json=body).status_code==404
    note=request('POST',f"/sessions/{first['id']}/feedback",json={'message':'私人学习说明哨兵'})
    report=request('POST',f"/sessions/{first['id']}/feedback",json=body)
    assert report.status_code==201,report.text
    assert report.json()['workspace_version_id']==first['workspace']['id']
    assert request('GET','/teacher/feedback').status_code==403
    assert request('GET','/teacher/evaluations').status_code==403
    teacher={'id':uuid4(),'role':'teacher'}
    app.dependency_overrides[teacher_principal]=lambda:teacher
    try:
        response=request('GET','/teacher/feedback')
        assert response.status_code==200,response.text
        assert note.json()['id'] not in {row['id'] for row in response.json()['items']}
        item=next(row for row in response.json()['items'] if row['id']==report.json()['id'])
        assert item['hint']['message']=='合成提示'
        assert not {'owner_id','session_id','username'}&set(item)
        assert '私人学习说明哨兵' not in response.text
        summary=request('GET','/teacher/observations')
        assert summary.status_code==200
        assert set(summary.json())=={'items','scope'}
        for row in summary.json()['items']:
            assert set(row)=={'exercise_id','exercise_version','kind','status','outcome','count'}
        dashboard=request('GET','/teacher/evaluations')
        assert dashboard.status_code==200,dashboard.text
        assert set(dashboard.json())=={'items','scope'}
        key=uuid4();review={'disposition':'confirmed','message':'已确认，将修正提示策略。'}
        path='/teacher/feedback/'+report.json()['id']+'/reviews'
        first_review=request('POST',path,key=key,json=review)
        assert first_review.status_code==201,first_review.text
        assert request('POST',path,key=key,json=review).json()==first_review.json()
        refreshed=next(row for row in request('GET','/teacher/feedback').json()['items'] if row['id']==report.json()['id'])
        assert refreshed['review']['disposition']=='confirmed'
        history=request('GET',f"/sessions/{first['id']}/history").json()['items']
        assert any(row['kind']=='feedback_review' and row['correction_of']==report.json()['id'] for row in history)
        assert request('POST','/teacher/feedback/'+note.json()['id']+'/reviews',json=review).status_code==404
    finally:
        app.dependency_overrides.pop(teacher_principal,None)
        # 教师的重复请求记录使用单独owner，避免遗留合成测试数据。
        with admin.begin() as connection:
            connection.execute(delete(request_intents).where(request_intents.c.owner_id==teacher['id']))


def test_feedback_for_old_hint_keeps_the_hint_code_version(learner):
    session=start();_,admin=learner;identifier=uuid4();original=session['workspace']['id']
    with admin.begin() as connection:
        connection.execute(insert(turns).values(id=identifier,session_id=session['id'],workspace_version_id=original,
            message='synthetic',hint_level='conceptual',status='finished'))
    saved=request('PUT',f"/sessions/{session['id']}/workspace",json={'code':'// new',
        'expected_workspace_version_id':original})
    assert saved.status_code==201
    response=request('POST',f"/sessions/{session['id']}/feedback",json={'message':'旧提示需要复核。',
        'category':'misdiagnosis','hint_id':str(identifier)})
    assert response.status_code==201,response.text
    assert response.json()['workspace_version_id']==original


def test_a_teacher_cannot_read_or_review_feedback_from_another_teachers_course(learner):
    sample=start();_,admin=learner;owner=uuid4();course_id='feedback-'+uuid4().hex[:12]
    exercise_id=course_id+'-exercise';session=None;hint_id=uuid4()
    snapshot={**sample['exercise'],'exercise_id':exercise_id}
    try:
        with admin.begin() as connection:
            connection.execute(text("INSERT INTO users(id,username,password_hash,role) VALUES(:id,:name,'not-a-login-hash','teacher')"),
                {'id':owner,'name':course_id})
            connection.execute(insert(courses).values(id=course_id,title='合成隔离课程',owner_id=owner))
            connection.execute(insert(exercise_versions).values(exercise_id=exercise_id,version='1.0.0',course_id=course_id,
                snapshot=snapshot,content_sha256=canonical_hash(snapshot)))
        created=request('POST','/sessions',json={'exercise_id':exercise_id,'exercise_version':'1.0.0'})
        assert created.status_code==201;session=created.json()
        with admin.begin() as connection:
            connection.execute(insert(turns).values(id=hint_id,session_id=session['id'],workspace_version_id=session['workspace']['id'],
                message='synthetic',hint_level='conceptual',status='finished'))
        feedback=request('POST',f"/sessions/{session['id']}/feedback",json={'category':'misdiagnosis','hint_id':str(hint_id),'message':'跨教师哨兵'})
        assert feedback.status_code==201;identifier=feedback.json()['id']
        app.dependency_overrides[teacher_principal]=lambda:{'id':uuid4(),'role':'teacher'}
        hidden=request('GET','/teacher/feedback')
        assert '跨教师哨兵' not in hidden.text
        assert request('POST',f'/teacher/feedback/{identifier}/reviews',json={'disposition':'confirmed','message':'不允许'}).status_code==404
        app.dependency_overrides[teacher_principal]=lambda:{'id':owner,'role':'teacher'}
        assert identifier in {item['id'] for item in request('GET','/teacher/feedback').json()['items']}
    finally:
        app.dependency_overrides.pop(teacher_principal,None)
        with admin.begin() as connection:
            if session:connection.execute(delete(sessions).where(sessions.c.id==session['id']))
            connection.execute(delete(exercise_versions).where(exercise_versions.c.exercise_id==exercise_id))
            connection.execute(delete(courses).where(courses.c.id==course_id))
            connection.execute(text('DELETE FROM users WHERE id=:id'),{'id':owner})
