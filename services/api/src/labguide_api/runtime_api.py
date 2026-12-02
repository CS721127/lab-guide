"""展示当前开放范围和可运行的已审核示例，不公开教师参考实现。"""
from hashlib import sha256
import json

from uuid import UUID
from fastapi import APIRouter,Response
from sqlalchemy import select
from labguide_api.database import ROOT
from labguide_api.learning import Owner,owned_session
from labguide_api.run_store import local_code_enabled
from labguide_api.database import app_engine
from labguide_api.tables import workspace_versions,execution_runs
from labguide_api.teacher import approvals
from labguide_api import toolchains

router=APIRouter(tags=['runtime'])


@router.get('/runtime/capabilities')
def capabilities(response:Response,owner:Owner,session_id:UUID|None=None):
    response.headers['Cache-Control']='no-store'
    samples=[]
    for entry in json.loads((ROOT/'deploy/reviewed-sources.json').read_text()):
        path=(ROOT/entry['path']).resolve()
        if not path.is_relative_to(ROOT): continue
        content=path.read_bytes()
        if sha256(content).hexdigest()!=entry['sha256']: continue
        samples.append({'title':entry['title'],'sha256':entry['sha256'],'code':content.decode('utf-8')})
    current_approved=False
    workspace_id=None;verified=False
    if session_id:
        with app_engine().connect() as connection:
            session=owned_session(connection,session_id,owner)
            workspace_id=session['current_workspace_version_id']
            digest=connection.execute(select(workspace_versions.c.code_sha256).where(
                workspace_versions.c.id==session['current_workspace_version_id'])).scalar_one()
            current_approved=connection.execute(select(approvals.c.code_sha256).where(approvals.c.code_sha256==digest,
                approvals.c.exercise_id==session['exercise_id'],approvals.c.exercise_version==session['exercise_version'])).first() is not None
            verified=connection.execute(select(execution_runs.c.id).where(execution_runs.c.session_id==session_id,
                execution_runs.c.workspace_version_id==workspace_id,execution_runs.c.kind=='verification',
                execution_runs.c.status=='finished',execution_runs.c.outcome=='passed').limit(1)).first() is not None
    enabled = local_code_enabled()
    return {'mode':'local_workspace' if enabled else 'reviewed_local_demo',
            'arbitrary_execution_enabled':enabled,'reviewed_samples':samples,'current_code_approved':current_approved,
            'workspace_version_id':workspace_id,'verification_passed':verified,
            'toolchains':toolchains.catalog(),
            'notice':'可运行已保存的代码。' if enabled else '当前环境只运行已审核代码。'}
