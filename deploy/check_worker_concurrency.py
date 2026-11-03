"""真实独立worker＋确定性慢模型替身；不消耗NVIDIA、不修改主库。"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import UUID,uuid4

from httpx import ASGITransport,AsyncClient
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine,delete,select
from labguide_api import learning
from labguide_api.course_import import import_sample_course
from labguide_api.database import ROOT,app_engine,database_url,checkpoint_url
from labguide_api.main import app
from labguide_api.model_budget import requests
from labguide_api.tables import sessions,request_intents,execution_runs


def fake_agent_child(ready):
    from labguide_api.nvidia import NvidiaClient
    def complete(self,messages,**kwargs):
        Path(ready).write_text('模型替身已进入等待，未调用外部端点。')
        time.sleep(30)
        context=json.loads(messages[1]['content'])
        return {'content':json.dumps({'message':'观察末尾换行与EOF的区别。','citations':[context['sources'][0]['id']],
                'kind':'hint','hypothesis':True},ensure_ascii=False),'tool_calls':[],
                'model':self.model,'usage':{},'duration_ms':30000}
    NvidiaClient.complete=complete
    spec=importlib.util.spec_from_file_location('concurrency_worker',ROOT/'services/runner/worker.py')
    worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    worker.main(['--role','agent','--once'])


def main():
    if os.environ.get('LABGUIDE_DB_NAME')!='labguide_test': raise SystemExit('只允许labguide_test。')
    owner=uuid4();app.dependency_overrides[learning.local_owner]=lambda:owner
    admin=create_engine(database_url(admin=True),hide_parameters=True);child=None;turn_id=None
    try:
        import_sample_course()
        async def create():
            async with AsyncClient(transport=ASGITransport(app=app),base_url='http://127.0.0.1') as client:
                async def post(path,body,status):
                    response=await client.post(path,headers={'Idempotency-Key':str(uuid4())},json=body)
                    assert response.status_code==status,response.text
                    return response.json()
                session=await post('/sessions',{'exercise_id':'c-file-001','exercise_version':'1.0.0'},201)
                turn=await post(f"/sessions/{session['id']}/agent-turns",{'workspace_version_id':session['workspace']['id'],
                    'message':'请解释EOF。','hint_level':'conceptual'},202)
                run=await post(f"/sessions/{session['id']}/runs",{'workspace_version_id':session['workspace']['id']},202)
                return turn,run
        turn,run=asyncio.run(create());turn_id=turn['id']
        with tempfile.TemporaryDirectory(prefix='labguide-concurrency-') as directory:
            ready=str(Path(directory)/'ready')
            env={**os.environ,'PYTHONPATH':str(ROOT/'services/api/src'),'NVIDIA_API_KEY':'synthetic-concurrency-test',
                 'LABGUIDE_RETRIEVAL_MODE':'bm25'}
            child=subprocess.Popen([sys.executable,__file__,'--fake-agent-child',ready],cwd=ROOT,env=env,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            deadline=time.monotonic()+15
            while not Path(ready).exists():
                if child.poll() is not None or time.monotonic()>deadline: raise RuntimeError('slow_model_did_not_start')
                time.sleep(0.05)
            started=time.monotonic()
            subprocess.run([sys.executable,'services/runner/worker.py','--role','execution','--once'],cwd=ROOT,env=env,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=25)
            with app_engine().connect() as connection:
                finished=connection.execute(select(execution_runs).where(execution_runs.c.id==UUID(run['id']))).mappings().one()
            elapsed=round(time.monotonic()-started,3)
            assert finished['status']=='finished' and child.poll() is None
            report={'scope':'独立测试库真实Agent/执行worker；模型边界替换为30秒等待，代码仍在真实容器执行',
                'passed':True,'simulated_model_delay_seconds':30,'execution_finished_seconds':elapsed,
                'execution_finished_while_model_pending':True,'execution_outcome':finished['outcome'],'nvidia_requests_added':0}
            (ROOT/'docs/reports/worker-concurrency-2026-11-03.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(report,ensure_ascii=False))
    finally:
        if child and child.poll() is None: child.kill();child.wait(timeout=5)
        if turn_id:
            with PostgresSaver.from_conn_string(checkpoint_url()) as saver:saver.delete_thread(turn_id)
        with admin.begin() as connection:
            connection.execute(delete(requests).where(requests.c.owner_id==owner))
            connection.execute(delete(request_intents).where(request_intents.c.owner_id==owner))
            connection.execute(delete(sessions).where(sessions.c.owner_id==owner))
        admin.dispose();app.dependency_overrides.pop(learning.local_owner,None)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--fake-agent-child':fake_agent_child(sys.argv[2])
    else:main()
