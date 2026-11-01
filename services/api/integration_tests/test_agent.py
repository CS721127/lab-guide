import json
from uuid import uuid4

from sqlalchemy import delete,select

from test_learning import learner,course,start,request
from labguide_api.agent_worker import process_agent_one
from labguide_api.model_budget import requests
from labguide_api.nvidia import NvidiaClient
from labguide_api.run_store import claim_run,finalize_run


def test_native_checkpoint_waits_for_tool_and_resumes_with_one_model_call_per_step(learner,monkeypatch):
    owner,admin=learner
    monkeypatch.setenv('NVIDIA_API_KEY','test-only')
    calls=[]
    def complete(self,messages,**kwargs):
        calls.append(1)
        if len(calls)==1:
            return {'content':'','tool_calls':[{'id':'test-call','type':'function','function':{
                'name':'run_public_tests','arguments':'{}'}}],'model':'test','usage':{},'duration_ms':1}
        context=json.loads(messages[1]['content'])
        source=context['sources'][0]['id']
        return {'content':json.dumps({'message':'比较有换行与无换行的文件，观察循环读到了什么。',
            'citations':[source],'kind':'hint','hypothesis':True},ensure_ascii=False),
            'tool_calls':[],'model':'test','usage':{},'duration_ms':1}
    monkeypatch.setattr(NvidiaClient,'complete',complete)
    session=start()
    key=uuid4()
    body={'workspace_version_id':session['workspace']['id'],'message':'请给我一个概念提示。','hint_level':'conceptual'}
    created=request('POST',f"/sessions/{session['id']}/agent-turns",key=key,json=body)
    assert created.status_code==202,created.text
    turn=created.json()
    try:
        assert request('POST',f"/sessions/{session['id']}/agent-turns",key=key,json=body).json()==turn
        assert process_agent_one()
        waiting=request('GET',f"/agent-turns/{turn['id']}")
        assert waiting.json()['status']=='waiting_tool',waiting.text
        assert len(calls)==1
        run=claim_run()
        assert run is not None
        assert finalize_run(run,'test_failed',{'tests':[]})
        assert process_agent_one()
        final=request('GET',f"/agent-turns/{turn['id']}")
        assert final.json()['status']=='finished',final.text
        assert final.json()['result']['sources']
        assert len(calls)==2
        assert process_agent_one() is False
    finally:
        from langgraph.checkpoint.postgres import PostgresSaver
        from labguide_api.database import checkpoint_url
        with PostgresSaver.from_conn_string(checkpoint_url()) as saver: saver.delete_thread(turn['id'])
        with admin.begin() as connection:
            connection.execute(delete(requests).where(requests.c.owner_id==owner))
