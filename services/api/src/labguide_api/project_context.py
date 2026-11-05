"""项目自述只追加修订；系统依据与自述分别呈现。"""
from uuid import UUID, uuid4

from fastapi import APIRouter, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import insert, select

from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.history import events
from labguide_api.learning import Owner, IntentKey, exercise_snapshot, owned_session, perform_intent
from labguide_api.tables import execution_runs, workspace_versions

router = APIRouter(tags=['project-context'])


class SaveProjectContext(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_context_id: UUID | None = None
    goal: str = Field(default='', max_length=800)
    current_work: str = Field(default='', max_length=800)
    blocker: str = Field(default='', max_length=800)

    @field_validator('goal','current_work','blocker')
    @classmethod
    def valid_text(cls,value):
        if '\0' in value:raise ValueError('NUL is not supported')
        try:value.encode('utf-8')
        except UnicodeEncodeError:raise ValueError('Use valid UTF-8 text') from None
        return value


def latest_declaration(connection, session_id):
    row = connection.execute(select(events).where(events.c.session_id == session_id,
        events.c.kind == 'project_context').order_by(events.c.created_at.desc(), events.c.id.desc())
        .limit(1)).mappings().one_or_none()
    return jsonable_encoder({'id': row['id'], 'created_at': row['created_at'],
        **row['payload']}) if row else None


def context_basis(connection, session, workspace_id, declaration):
    snapshot = exercise_snapshot(connection, session['exercise_id'], session['exercise_version'])
    workspace = connection.execute(select(workspace_versions).where(
        workspace_versions.c.id == workspace_id, workspace_versions.c.session_id == session['id'])).mappings().one()
    public = connection.execute(select(execution_runs.c.id, execution_runs.c.status, execution_runs.c.outcome)
        .where(execution_runs.c.session_id == session['id'], execution_runs.c.workspace_version_id == workspace_id,
               execution_runs.c.kind == 'public').order_by(execution_runs.c.created_at.desc(), execution_runs.c.id.desc())
        .limit(1)).mappings().one_or_none()
    verified = connection.execute(select(execution_runs.c.id).where(execution_runs.c.session_id == session['id'],
        execution_runs.c.workspace_version_id == workspace_id, execution_runs.c.kind == 'verification',
        execution_runs.c.status == 'finished', execution_runs.c.outcome == 'passed').limit(1)).first() is not None
    return jsonable_encoder({'task': {key: snapshot[key] for key in
        ('exercise_id', 'version', 'title', 'language', 'entrypoint')},
        'workspace': {key: workspace[key] for key in ('id', 'sequence', 'code_sha256')},
        'declaration': declaration, 'public_execution': dict(public) if public else None,
        'independent_verification_passed': verified})


@router.get('/sessions/{session_id}/project-context')
def get_project_context(session_id: UUID, response: Response, owner: Owner):
    response.headers['Cache-Control'] = 'no-store'
    with app_engine().connect() as connection:
        session = owned_session(connection, session_id, owner)
        return context_basis(connection, session, session['current_workspace_version_id'],
                             latest_declaration(connection, session_id))


@router.put('/sessions/{session_id}/project-context', status_code=201)
def save_project_context(session_id: UUID, body: SaveProjectContext, key: IntentKey, owner: Owner):
    with app_engine().connect() as connection:
        owned_session(connection, session_id, owner)

    def save(connection):
        session = owned_session(connection, session_id, owner, lock=True)
        previous = latest_declaration(connection, session_id)
        if (previous['id'] if previous else None) != (str(body.expected_context_id) if body.expected_context_id else None):
            raise APIError(409, 'project_context_conflict', 'Project context changed. Compare the saved revision before retrying.')
        fields = {name: getattr(body, name).strip() for name in ('goal', 'current_work', 'blocker')}
        row = connection.execute(insert(events).values(id=uuid4(), owner_id=owner, session_id=session_id,
            workspace_version_id=session['current_workspace_version_id'], kind='project_context',
            payload=fields, correction_of=body.expected_context_id).returning(events)).mappings().one()
        return jsonable_encoder({'id': row['id'], 'created_at': row['created_at'], **fields})

    result = perform_intent(owner, f'/sessions/{session_id}/project-context', key, body.model_dump(mode='json'), save)
    return JSONResponse(status_code=201, content=result, headers={'Cache-Control': 'no-store'})
