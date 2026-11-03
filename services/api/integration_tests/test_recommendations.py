from uuid import uuid4
import pytest
from sqlalchemy import delete,insert
from test_learning import learner,start,request,course
from labguide_api.concepts import bind_concepts,concept_map
from labguide_api.learning import canonical_hash
from labguide_api.run_store import claim_run,finalize_run
from labguide_api.tables import courses,exercise_versions


def test_recommendations_use_shared_concepts_and_current_verification(learner):
    session=start();_,admin=learner;course_id='concept-'+uuid4().hex[:12]
    related=course_id+'-related';unrelated=course_id+'-unrelated'
    try:
        with admin.begin() as connection:
            connection.execute(insert(courses).values(id=course_id,title='合成概念课程'))
            for identifier,concepts in [(related,['file_io','edge_cases']),(unrelated,['text_encoding'])]:
                snapshot={**session['exercise'],'exercise_id':identifier}
                connection.execute(insert(exercise_versions).values(exercise_id=identifier,version='1.0.0',course_id=course_id,
                    snapshot=snapshot,content_sha256=canonical_hash(snapshot)))
                bind_concepts(connection,identifier,'1.0.0',concepts)
            with pytest.raises(ValueError,match='frozen'):
                bind_concepts(connection,related,'1.0.0',['text_encoding'])
        path=f"/sessions/{session['id']}/recommendations"
        assert request('GET',path).json()['items']==[]
        request('POST',f"/sessions/{session['id']}/verify",json={'workspace_version_id':session['workspace']['id']})
        run=claim_run();assert run['kind']=='verification'
        assert finalize_run(run,'passed',{'passed':True,'summary':'合成数据库规则检查，未执行学生代码。'})
        response=request('GET',path);assert response.status_code==200,response.text
        items=response.json()['items'];identifiers={item['exercise_id'] for item in items}
        assert related in identifiers and unrelated not in identifiers
        recommendation=next(item for item in items if item['exercise_id']==related)
        assert {item['id'] for item in recommendation['shared_concepts']}=={'file_io','edge_cases'}
        assert recommendation['previously_verified'] is False
        changed=request('PUT',f"/sessions/{session['id']}/workspace",json={'code':'// new version',
            'expected_workspace_version_id':session['workspace']['id']})
        assert changed.status_code==201
        assert request('GET',path).json()['items']==[]
    finally:
        with admin.begin() as connection:
            connection.execute(delete(exercise_versions).where(exercise_versions.c.course_id==course_id))
            connection.execute(delete(courses).where(courses.c.id==course_id))
