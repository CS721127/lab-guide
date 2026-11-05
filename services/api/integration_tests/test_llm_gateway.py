"""真实数据库负责去重、预算及冷却；模型边界模拟，不花免费额度。"""
from uuid import uuid4
import pytest
from sqlalchemy import delete, select

from test_learning import learner, course
from labguide_api import llm_gateway as gateway
from labguide_api import model_budget
from labguide_api.nvidia import ModelError


@pytest.fixture
def pool(learner,monkeypatch):
    with learner[1].begin() as connection:
        connection.execute(delete(gateway.health))
    specs=[{'id':name,'model':name+'-test','priority':i,'quality':'test','rpm':1000,'rpd':1000,'tpm':1000000,'tpd':10000000}
           for i,name in enumerate(('google','nvidia'))]
    monkeypatch.setattr(gateway,'eligible_specs',lambda allowed: [s for s in specs if s['id'] in allowed])
    monkeypatch.setattr(gateway,'quota_spec',lambda name: next(s for s in specs if s['id']==name))
    monkeypatch.setattr(model_budget,'daily_limit',lambda:10000)
    calls=[]
    outcomes={}
    class Provider:
        def __init__(self,name):self.name=name
        def complete(self,*args,**kwargs):
            calls.append(self.name)
            outcome=outcomes.get(self.name)
            if outcome:raise outcome
            return {'content':'可见提示','tool_calls':[],'model':self.name+'-test','usage':{},'duration_ms':10}
    monkeypatch.setattr(gateway,'make_provider',lambda spec:Provider(spec['id']))
    yield calls,outcomes
    with learner[1].begin() as connection:
        connection.execute(delete(gateway.calls).where(gateway.calls.c.owner_id==learner[0]))
        connection.execute(delete(model_budget.requests).where(model_budget.requests.c.owner_id==learner[0]))
        connection.execute(delete(gateway.health))


def test_explicit_429_fails_over_and_replay_does_not_send_twice(learner,pool):
    invoked,outcomes=pool
    outcomes['google']=ModelError('model_rate_limited',retry_after=120)
    key=uuid4(); messages=[{'role':'user','content':'test'}]
    result=gateway.generate(learner[0],messages,request_id=key,allowed_providers=['google','nvidia'])
    assert invoked==['google','nvidia']
    assert result['provider']=='nvidia'
    assert result['routing'][0]['reason']=='model_rate_limited'
    assert gateway.generate(learner[0],messages,request_id=key,allowed_providers=['google','nvidia'])==result
    assert invoked==['google','nvidia']
    gateway.generate(learner[0],messages,allowed_providers=['google','nvidia'])
    assert invoked==['google','nvidia','nvidia']
    with learner[1].connect() as connection:
        assert len(connection.execute(select(model_budget.requests).where(model_budget.requests.c.owner_id==learner[0])).all())==3


@pytest.mark.parametrize('code',['model_safety_refusal','model_timeout','model_transport_unknown','model_invalid_response'])
def test_safety_or_unknown_response_never_tries_another_provider(learner,pool,code):
    invoked,outcomes=pool; outcomes['google']=ModelError(code)
    key=uuid4(); messages=[{'role':'user','content':'test'}]
    for _ in range(2):
        with pytest.raises(ModelError,match=code):gateway.generate(learner[0],messages,request_id=key,allowed_providers=['google','nvidia'])
    assert invoked==['google']


def test_authentication_failure_disables_provider_durably(learner,pool):
    invoked,outcomes=pool;outcomes['google']=ModelError('model_authentication_failed')
    gateway.generate(learner[0],[{'role':'user','content':'test'}],allowed_providers=['google','nvidia'])
    with learner[1].connect() as connection:
        assert connection.execute(select(gateway.health.c.blocked_reason).where(gateway.health.c.provider=='google')).scalar_one()=='model_authentication_failed'
    with pytest.raises(ModelError,match='provider_disabled'):
        gateway.generate(learner[0],[{'role':'user','content':'again'}],allowed_providers=['google'])
    assert invoked==['google','nvidia']


def test_provider_day_quota_is_shared_across_request_ids(learner,pool,monkeypatch):
    invoked,_=pool
    original=gateway.quota_spec
    monkeypatch.setattr(gateway,'quota_spec',lambda name:{**original(name),'rpd':1})
    for content in ('one','two'):
        if content=='one':gateway.generate(learner[0],[{'role':'user','content':content}],allowed_providers=['google'])
        else:
            with pytest.raises(ModelError,match='provider_daily_limit'):
                gateway.generate(learner[0],[{'role':'user','content':content}],allowed_providers=['google'])
    assert invoked==['google']


def test_concurrent_duplicate_cannot_dispatch_twice(learner,pool,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered,release=Event(),Event()
    def make(spec):
        class Provider:
            def complete(self,*args,**kwargs):
                entered.set()
                assert release.wait(5)
                return {'content':'done','tool_calls':[],'model':'google-test','usage':{},'duration_ms':1}
        return Provider()
    monkeypatch.setattr(gateway,'make_provider',make)
    key=uuid4();messages=[{'role':'user','content':'same'}]
    with ThreadPoolExecutor(max_workers=1) as executor:
        future=executor.submit(gateway.generate,learner[0],messages,request_id=key,allowed_providers=['google'])
        try:
            assert entered.wait(5)
            with pytest.raises(ModelError,match='model_request_outcome_unknown'):
                gateway.generate(learner[0],messages,request_id=key,allowed_providers=['google'])
        finally:release.set()
        result=future.result()
    assert gateway.generate(learner[0],messages,request_id=key,allowed_providers=['google'])==result


def test_existing_nvidia_checkpoint_request_is_replayed_without_new_dispatch(learner,pool):
    from sqlalchemy import insert
    invoked,_=pool
    key=uuid4();messages=[{'role':'user','content':'existing checkpoint'}]
    payload={'messages':messages,'tools':None,'max_tokens':1024,'model':'old-model'}
    response={'content':'old visible hint','tool_calls':[],'model':'old-model','usage':{},'duration_ms':1}
    with learner[1].begin() as connection:
        connection.execute(insert(model_budget.requests).values(id=key,owner_id=learner[0],
            request_sha256=gateway.canonical_hash(payload),model='old-model',status='completed',response=response))
    result=gateway.generate(learner[0],messages,request_id=key,allowed_providers=['nvidia'])
    assert result['content']=='old visible hint' and result['provider']=='nvidia'
    assert not invoked


def test_personal_limit_counts_physical_attempts_across_providers(learner,pool,monkeypatch):
    invoked,outcomes=pool
    monkeypatch.setattr(gateway,'owner_limit',lambda connection,owner:1)
    outcomes['google']=ModelError('model_unavailable')
    with pytest.raises(ModelError,match='student_model_budget_exhausted'):
        gateway.generate(learner[0],[{'role':'user','content':'test'}],allowed_providers=['google','nvidia'])
    assert invoked==['google']
