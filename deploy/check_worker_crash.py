"""在独立测试库真实杀死 worker，等待正常租约到期后恢复，不缩短120秒期限。"""
import asyncio
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
from uuid import UUID,uuid4

from httpx import ASGITransport,AsyncClient
from sqlalchemy import create_engine,delete,select,text
from labguide_api.database import ROOT,database_url,app_engine
from labguide_api.container_runner import docker,remove,reap_orphans
from labguide_api.course_import import import_sample_course
from labguide_api import learning
from labguide_api.main import app
from labguide_api.run_store import finalize_run
from labguide_api.tables import execution_runs,sessions,request_intents

def main():
    if os.environ.get('LABGUIDE_DB_NAME')!='labguide_test': raise SystemExit('仅允许独立 labguide_test 数据库。')
    owner=uuid4();app.dependency_overrides[learning.local_owner]=lambda:owner
    admin=create_engine(database_url(admin=True),hide_parameters=True)
    child=None;owned_containers=[]
    try:
        import_sample_course()
        async def create():
            async with AsyncClient(transport=ASGITransport(app=app),base_url='http://127.0.0.1') as client:
                response=await client.post('/sessions',headers={'Idempotency-Key':str(uuid4())},json={'exercise_id':'c-file-001','exercise_version':'1.0.0'})
                response.raise_for_status();session=response.json()
                run=await client.post(f"/sessions/{session['id']}/runs",headers={'Idempotency-Key':str(uuid4())},json={'workspace_version_id':session['workspace']['id']})
                run.raise_for_status();return run.json()['id']
        identifier=UUID(asyncio.run(create()))
        env={**os.environ,'PYTHONPATH':str(ROOT/'services/api/src')}
        command=[sys.executable,'services/runner/worker.py','--role','execution','--once']
        child=subprocess.Popen(command,cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        stop=time.monotonic()+30;original=None
        while time.monotonic()<stop:
            with app_engine().connect() as connection:
                original=connection.execute(select(execution_runs).where(execution_runs.c.id==identifier)).mappings().one()
            owned_containers=docker('ps','-q','--filter','label=labguide.run_id='+str(identifier)).decode().split()
            if original['status']=='running' and owned_containers: break
            if child.poll() is not None: raise RuntimeError('worker completed before fault injection')
            time.sleep(0.03)
        else: raise RuntimeError('worker did not enter a running container')
        child.kill();child.wait(timeout=5);child=None
        killed_at=datetime.now(timezone.utc)
        print('已真实终止 worker，等待原始120秒租约到期；不修改数据库时间或期限。',flush=True)
        while datetime.now(timezone.utc)<=original['lease_expires_at']:
            time.sleep(min(1,max(0.01,(original['lease_expires_at']-datetime.now(timezone.utc)).total_seconds())))
        subprocess.run(command,cwd=ROOT,env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=100)
        with app_engine().connect() as connection:
            recovered=connection.execute(select(execution_runs).where(execution_runs.c.id==identifier)).mappings().one()
        late_accepted=finalize_run(dict(original),'passed',{'synthetic_late':True})
        assert recovered['status']=='finished' and recovered['attempt']==2 and not late_accepted
        # 180秒孤儿回收阈值也按真实时间等待，不删除其他项目资源。
        while (datetime.now(timezone.utc)-killed_at).total_seconds()<181:
            time.sleep(1)
        reaped=reap_orphans()
        remaining=docker('ps','-aq','--filter','label=labguide.run_id='+str(identifier)).decode().split()
        assert not remaining
        report={'scope':'真实进程终止与正常期限恢复；独立测试库；固定已审核起始代码',
            'run_id':str(identifier),'original_attempt':original['attempt'],'recovered_attempt':recovered['attempt'],
            'attempt_id_changed':original['attempt_id']!=recovered['attempt_id'],'late_result_rejected':not late_accepted,
            'outcome':recovered['outcome'],'lease_seconds':120,'killed_at':killed_at.isoformat(),
            'finished_at':datetime.now(timezone.utc).isoformat(),'orphan_containers_remaining':remaining,'reaped_count':len(reaped)}
        (ROOT/'docs/reports/worker-crash-2026-11-01.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False))
    finally:
        if child and child.poll() is None: child.kill();child.wait()
        for identifier in owned_containers:
            try: remove(identifier)
            except Exception: pass
        with admin.begin() as connection:
            connection.execute(delete(request_intents).where(request_intents.c.owner_id==owner))
            connection.execute(delete(sessions).where(sessions.c.owner_id==owner))
        admin.dispose();app.dependency_overrides.pop(learning.local_owner,None)

if __name__=='__main__':main()
