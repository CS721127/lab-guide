from copy import deepcopy
from uuid import uuid4
import pytest
from sqlalchemy import delete,insert,select,text,update
from test_learning import learner,course,request
from labguide_api.learning import canonical_hash
from labguide_api.nvidia import ModelError
from labguide_api.tables import exercise_versions


@pytest.fixture
def material_course(learner):
    from labguide_api import material_index
    _,admin=learner;identifier='index-probe-'+uuid4().hex[:16]
    with admin.begin() as connection:
        sample=connection.execute(select(exercise_versions).where(exercise_versions.c.exercise_id=='c-file-001')).mappings().one()
        snapshot=deepcopy(sample['snapshot']);snapshot['exercise_id']=identifier
        snapshot['materials']=[{'id':'public-note','version':'1','content':'# 学生公开章\n读取返回值与EOF。'}]
        connection.execute(insert(exercise_versions).values(exercise_id=identifier,version='1.0.0',course_id=sample['course_id'],
            snapshot=snapshot,content_sha256=canonical_hash(snapshot)))
    try:yield material_index,identifier,admin
    finally:
        with admin.begin() as connection:
            connection.execute(delete(material_index.jobs).where(material_index.jobs.c.exercise_id==identifier))
            connection.execute(text('DELETE FROM material_vectors WHERE exercise_id=:id'),{'id':identifier})
            connection.execute(delete(exercise_versions).where(exercise_versions.c.exercise_id==identifier))


def test_published_material_index_is_queued_once_and_becomes_available(material_course,monkeypatch):
    index,identifier,admin=material_course;calls=[]
    def embed(owner,texts,kind,request_id):
        calls.extend(texts)
        return {'vectors':[[0.1]*512 for _ in texts]}
    monkeypatch.setattr(index,'embed_with_budget',embed)
    with admin.begin() as connection:
        first=index.enqueue_index(connection,identifier,'1.0.0')
        assert index.enqueue_index(connection,identifier,'1.0.0')==first
    assert index.process_index_one()
    result=request('GET',f'/exercises/{identifier}/versions/1.0.0/materials/index')
    assert result.status_code==200,result.text
    assert result.json()['status']=='finished' and result.json()['indexed_chunks']==1
    assert len(calls)==1 and '学生公开章' in calls[0]
    with admin.begin() as connection:
        assert index.enqueue_index(connection,identifier,'1.0.0')==first
    assert not index.process_index_one()


def test_index_provider_failure_is_visible_and_keyword_search_still_works(material_course,monkeypatch):
    index,identifier,admin=material_course
    def unavailable(*args,**kwargs):raise ModelError('model_rate_limited')
    monkeypatch.setattr(index,'embed_with_budget',unavailable)
    with admin.begin() as connection:index.enqueue_index(connection,identifier,'1.0.0')
    assert index.process_index_one()
    result=request('GET',f'/exercises/{identifier}/versions/1.0.0/materials/index').json()
    assert result['status']=='failed' and result['error_code']=='model_rate_limited'
    found=request('GET',f'/exercises/{identifier}/versions/1.0.0/materials/search',params={'q':'EOF'})
    assert found.status_code==200 and found.json()['items']


def test_old_chunking_task_does_not_block_a_new_index_and_missing_vectors_are_visible(material_course,monkeypatch):
    index,identifier,admin=material_course
    monkeypatch.setattr(index,'embed_with_budget',lambda owner,texts,kind,request_id:{'vectors':[[0.1]*512 for _ in texts]})
    old=uuid4()
    with admin.begin() as connection:
        connection.execute(insert(index.jobs).values(id=old,exercise_id=identifier,exercise_version='1.0.0',model=index.MODEL,
            chunker_version='legacy-section-v1',request_namespace=uuid4(),status='finished'))
        current=index.enqueue_index(connection,identifier,'1.0.0')
        assert current!=old
    assert index.process_index_one()
    with admin.begin() as connection:
        assert index.index_status(connection,identifier,'1.0.0')['status']=='finished'
        connection.execute(text('DELETE FROM material_vectors WHERE exercise_id=:id'),{'id':identifier})
        assert index.index_status(connection,identifier,'1.0.0')['status']=='incomplete'
        index.retry_index(connection,identifier,'1.0.0')
    assert index.process_index_one()
    assert request('GET',f'/exercises/{identifier}/versions/1.0.0/materials/index').json()['status']=='finished'
