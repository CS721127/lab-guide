from uuid import uuid4

import pytest
from sqlalchemy import delete

from test_learning import learner, course
from labguide_api import model_budget
from labguide_api.nvidia import ModelError,DEFAULT_MODEL


def test_daily_budget_and_request_replay_are_durable(learner,monkeypatch):
    owner,admin=learner
    calls=[]
    def complete(self,*args,**kwargs):
        calls.append(1)
        return {'content':'visible','tool_calls':[],'model':'test','usage':{}}
    monkeypatch.setattr(model_budget.NvidiaClient,'complete',complete)
    monkeypatch.setattr(model_budget,'model_settings',lambda:{'api_key':'test-only','model':DEFAULT_MODEL})
    with admin.connect() as connection:
        baseline=model_budget.today_usage(connection)
    monkeypatch.setattr(model_budget,'daily_limit',lambda:baseline+1)
    identifier=uuid4()
    try:
        body=[{'role':'user','content':'test'}]
        first=model_budget.call_model(owner,body,request_id=identifier)
        assert model_budget.call_model(owner,body,request_id=identifier)==first
        assert len(calls)==1
        with pytest.raises(ModelError,match='model_budget_exhausted'):
            model_budget.call_model(owner,body)
    finally:
        with admin.begin() as connection:
            connection.execute(delete(model_budget.requests).where(model_budget.requests.c.owner_id==owner))
