"""Local sessions with immutable code and atomic replay of completed intents."""

from hashlib import sha256
import json
from typing import Annotated, Callable
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, Header, Response,Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection

from labguide_api.contracts import CreateSession, Exercise, LearningSession, SaveWorkspace, Workspace
from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.tables import exercise_versions, request_intents, sessions, workspace_versions,execution_runs
from labguide_api.auth import LOCAL_OWNER_ID,current_principal


router = APIRouter(tags=["learning"])


def local_owner(request:Request) -> UUID:
    return current_principal(request)['id']


Owner = Annotated[UUID, Depends(local_owner)]
IntentKey = Annotated[UUID, Header(alias="Idempotency-Key")]


def canonical_hash(value: dict) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def intent_lock_id(owner: UUID, operation: str, key: UUID) -> int:
    scope = f"{owner}:{operation}:{key}".encode("utf-8")
    return int.from_bytes(sha256(scope).digest()[:8], "big", signed=True)


def perform_intent(owner: UUID, operation: str, key: UUID, body: dict,
                   effect: Callable[[Connection], dict]) -> dict:
    scope = (request_intents.c.owner_id == owner,
             request_intents.c.operation == operation, request_intents.c.key == key)
    with app_engine().begin() as connection:
        # Nonblocking transaction lock makes the in-flight policy explicit; the PK also
        # enforces uniqueness. A hash collision only causes a harmless retry response.
        acquired = connection.execute(text("SELECT pg_try_advisory_xact_lock(:key)"),
            {"key": intent_lock_id(owner, operation, key)}).scalar_one()
        if not acquired:
            raise APIError(409, "request_in_progress", "This request is still in progress. Retry with the same key.")
        request_hash = canonical_hash(body)
        claimed = connection.execute(pg_insert(request_intents).values(
            owner_id=owner, operation=operation, key=key, request_sha256=request_hash,
        ).on_conflict_do_nothing().returning(request_intents.c.key)).scalar_one_or_none()
        if claimed is None:
            previous = connection.execute(select(request_intents).where(*scope)).mappings().one()
            if previous["request_sha256"] != request_hash:
                raise APIError(409, "idempotency_conflict", "This key was already used with different request fields.")
            return previous["response_body"]
        result = jsonable_encoder(effect(connection))
        connection.execute(update(request_intents).where(*scope).values(response_body=result))
        return result


def exercise_snapshot(connection: Connection, exercise_id: str, version: str) -> dict:
    snapshot = connection.execute(select(exercise_versions.c.snapshot).where(
        exercise_versions.c.exercise_id == exercise_id, exercise_versions.c.version == version,
    )).scalar_one_or_none()
    if snapshot is None:
        raise APIError(404, "exercise_not_found", "Exercise version was not found.")
    return snapshot


def owned_session(connection: Connection, identifier: UUID, owner: UUID, *, lock=False):
    query = select(sessions).where(sessions.c.id == identifier, sessions.c.owner_id == owner)
    if lock:
        # UPDATE permission is intentionally granted only on this mutable pointer.
        # PostgreSQL FOR NO KEY UPDATE requires UPDATE privilege on at least one column.
        query = query.with_for_update(key_share=True)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise APIError(404, "session_not_found", "Learning session was not found.")
    return row


def save_version(connection: Connection, session_id: UUID, sequence: int, code: str) -> dict:
    row = connection.execute(insert(workspace_versions).values(
        id=uuid4(), session_id=session_id, sequence=sequence, code=code,
        code_sha256=sha256(code.encode("utf-8")).hexdigest(),
    ).returning(workspace_versions)).mappings().one()
    connection.execute(update(sessions).where(sessions.c.id == session_id).values(
        current_workspace_version_id=row["id"]))
    return dict(row)


def session_view(connection: Connection, row) -> dict:
    workspace = connection.execute(select(workspace_versions).where(
        workspace_versions.c.id == row["current_workspace_version_id"],
        workspace_versions.c.session_id == row["id"],
    )).mappings().one()
    verification=connection.execute(select(execution_runs.c.status,execution_runs.c.outcome).where(
        execution_runs.c.session_id==row['id'],execution_runs.c.workspace_version_id==row['current_workspace_version_id'],
        execution_runs.c.kind=='verification').order_by(execution_runs.c.created_at.desc()).limit(1)).one_or_none()
    verified=connection.execute(select(execution_runs.c.id).where(execution_runs.c.session_id==row['id'],
        execution_runs.c.workspace_version_id==row['current_workspace_version_id'],execution_runs.c.kind=='verification',
        execution_runs.c.status=='finished',execution_runs.c.outcome=='passed').limit(1)).first()
    status='passed' if verified else 'not_verified' if verification is None else 'pending' if verification.status in ('queued','running') else \
        'passed' if verification.outcome=='passed' else 'unavailable' if verification.outcome=='infrastructure_error' else 'failed'
    return {**{key: row[key] for key in (
        "id", "exercise_id", "exercise_version", "current_workspace_version_id", "created_at",
    )}, "workspace": dict(workspace), "verification_status":status,
        "exercise": exercise_snapshot(connection, row["exercise_id"], row["exercise_version"])}


@router.get("/exercises/{exercise_id}/versions/{version}", response_model=Exercise)
def get_exercise(exercise_id: str, version: str, response: Response, owner: Owner):
    response.headers["Cache-Control"] = "no-store"
    with app_engine().connect() as connection:
        return exercise_snapshot(connection, exercise_id, version)


@router.post("/sessions", status_code=201, response_model=LearningSession)
def create_session(body: CreateSession, key: IntentKey, owner: Owner):
    def create(connection: Connection):
        snapshot = exercise_snapshot(connection, body.exercise_id, body.exercise_version)
        identifier = uuid4()
        connection.execute(insert(sessions).values(
            id=identifier, owner_id=owner, exercise_id=body.exercise_id,
            exercise_version=body.exercise_version,
        ))
        save_version(connection, identifier, 1, snapshot["starter_code"])
        return LearningSession.model_validate(
            session_view(connection, owned_session(connection, identifier, owner)),
        ).model_dump(mode="json")

    result = perform_intent(owner, "/sessions", key, body.model_dump(mode="json"), create)
    return JSONResponse(status_code=201, content=result, headers={"Cache-Control": "no-store"})


@router.get("/sessions/{session_id}", response_model=LearningSession)
def get_session(session_id: UUID, response: Response, owner: Owner):
    response.headers["Cache-Control"] = "no-store"
    with app_engine().connect() as connection:
        return session_view(connection, owned_session(connection, session_id, owner))


@router.put("/sessions/{session_id}/workspace", status_code=201, response_model=Workspace)
def save_workspace(session_id: UUID, body: SaveWorkspace, key: IntentKey, owner: Owner):
    def save(connection: Connection):
        row = owned_session(connection, session_id, owner, lock=True)
        if row["current_workspace_version_id"] != body.expected_workspace_version_id:
            raise APIError(409, "workspace_conflict", "A newer code version exists. Reload before saving.")
        sequence = connection.execute(select(workspace_versions.c.sequence).where(
            workspace_versions.c.id == row["current_workspace_version_id"],
        )).scalar_one()
        return Workspace.model_validate(
            save_version(connection, session_id, sequence + 1, body.code),
        ).model_dump(mode="json")

    # Ownership is also checked before replay, so inaccessible IDs never disclose saved code.
    with app_engine().connect() as connection:
        owned_session(connection, session_id, owner)
    result = perform_intent(owner, f"/sessions/{session_id}/workspace", key,
                            body.model_dump(mode="json"), save)
    return JSONResponse(status_code=201, content=result, headers={"Cache-Control": "no-store"})
