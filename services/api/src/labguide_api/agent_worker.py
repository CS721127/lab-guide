"""持久回合调度；检查点连接上的会话锁避免两个 worker 同时推进同一图。"""
import os
from uuid import UUID,uuid4

from fastapi.encoders import jsonable_encoder
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from langsmith import tracing_context
from sqlalchemy import and_,exists,func,or_,select,text,update

from labguide_api.agent_api import turns
from labguide_api.agent_graph import build_graph
from labguide_api.database import app_engine,checkpoint_url
from labguide_api.learning import intent_lock_id
from labguide_api.nvidia import ModelError
from labguide_api.tables import execution_runs as runs,sessions


def process_agent_one():
    completed_run=exists(select(runs.c.id).where(runs.c.id==turns.c.waiting_run_id,
        runs.c.status.in_(('finished','failed','cancelled'))))
    eligible=or_(turns.c.status=='queued',and_(turns.c.status=='waiting_tool',completed_run),
                 and_(turns.c.status=='running',turns.c.lease_expires_at<func.clock_timestamp()))
    with app_engine().connect() as connection:
        candidates=connection.execute(select(turns.c.id).where(eligible).order_by(turns.c.created_at).limit(8)).scalars().all()
    for identifier in candidates:
        with PostgresSaver.from_conn_string(checkpoint_url()) as saver:
            locked=saver.conn.execute('SELECT pg_try_advisory_lock(%s) AS locked',
                (intent_lock_id(identifier,'agent-worker',UUID(int=0)),)).fetchone()['locked']
            if not locked: continue
            with app_engine().begin() as connection:
                row=connection.execute(select(turns,sessions.c.owner_id).join(sessions,turns.c.session_id==sessions.c.id)
                    .where(turns.c.id==identifier,eligible).with_for_update(of=turns)).mappings().one_or_none()
                if row is None: continue
                attempt=uuid4()
                connection.execute(update(turns).where(turns.c.id==identifier).values(status='running',attempt_id=attempt,
                    lease_expires_at=func.clock_timestamp()+text("INTERVAL '480 seconds'")))
            graph=build_graph(saver)
            config={'configurable':{'thread_id':str(identifier)},'recursion_limit':12}
            routing=[]
            failure_trace=None
            try:
                snapshot=graph.get_state(config)
                if snapshot.values and not snapshot.next:
                    result=snapshot.values
                else:
                    inputs=({'turn':jsonable_encoder(dict(row)), 'tutor':True,
                             'quick':os.environ.get('LABGUIDE_QUICK_HINTS')=='1'}
                            if not snapshot.values else
                            Command(resume=True) if snapshot.interrupts else None)
                    # 不向 LangSmith 或任何其他观测供应商发送学生内容。
                    with tracing_context(enabled=False):
                        result=graph.invoke(inputs,config=config)
                waiting=bool(result.get('__interrupt__'))
                values={'status':'waiting_tool' if waiting else 'finished',
                    'result':None if waiting else result.get('result'),
                    'trace':result.get('trace',[]),'lease_expires_at':None,
                    'finished_at':None if waiting else func.now()}
            except ModelError as error:
                values={'status':'failed','error_code':error.code,'finished_at':func.now(),'lease_expires_at':None}
                routing=getattr(error,'routing',[])
                failure_trace=getattr(error,'trace',None)
            except Exception:
                values={'status':'failed','error_code':'agent_internal_error','finished_at':func.now(),'lease_expires_at':None}
            if values['status']=='failed':
                try:visible=failure_trace if failure_trace is not None else graph.get_state(config).values.get('trace',[])
                except Exception:visible=[]
                values['trace']=visible+[{'action':'stopped','reason':values['error_code'],'routing':routing}]
            with app_engine().begin() as connection:
                accepted=connection.execute(update(turns).where(turns.c.id==identifier,turns.c.attempt_id==attempt,
                    turns.c.lease_expires_at>=func.clock_timestamp()).values(**values)).rowcount
                if accepted and values['status']=='finished':
                    from labguide_api.history import record_observation
                    record_observation(connection,row['session_id'],row['workspace_version_id'],'hint_delivered',
                        {'hint_id':str(identifier),'hint_level':row['hint_level'],
                         'hypothesis':(values.get('result') or {}).get('hypothesis',True)},'hint:'+str(identifier))
            return True
    return False
