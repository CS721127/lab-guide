"""执行接口只入队；不会在 HTTP 线程内启动编译器。"""
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, insert, select, update, text

from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.learning import Owner, IntentKey, owned_session, exercise_snapshot, perform_intent, intent_lock_id
from labguide_api.run_insights import analyze
from labguide_api import toolchains
from labguide_api.tables import execution_runs as runs, sessions, workspace_versions

router = APIRouter(tags=["execution"])
TERMINAL = ("finished", "failed", "cancelled")


class SubmitRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_version_id: UUID
    # 公开运行可选择工具链；独立验收始终使用默认工具链。
    toolchain_id: str | None = None


def run_view(row, current_id):
    result = jsonable_encoder({key: row[key] for key in (
        "id", "session_id", "workspace_version_id", "code_sha256", "exercise_id", "exercise_version",
        "suite_version", "kind", "status", "outcome", "attempt", "cancel_requested", "result",
        "error_code", "created_at", "started_at", "finished_at", "toolchain_id",
    )} | {"is_current": row["workspace_version_id"] == current_id})
    if row["kind"] == "verification" and row["result"] is not None:
        infrastructure = row["outcome"] == "infrastructure_error"
        result["result"] = {"passed": None if infrastructure else row["outcome"] == "passed",
            "summary": "执行服务不可用，本次未得出验收结论。" if infrastructure else
            "当前版本通过独立验收。" if row["outcome"] == "passed" else "当前版本未通过独立验收。"}
    return result


def with_insights(connection, view, row, cache):
    """公开运行附上规则诊断；在读取时计算，规则改进后旧记录也能受益。"""
    if row["kind"] == "public" and row["status"] == "finished" and row["result"]:
        key = (row["exercise_id"], row["exercise_version"])
        if key not in cache:
            cache[key] = exercise_snapshot(connection, *key)["public_tests"]
        view["insights"] = analyze(row["result"], cache[key])
    return view


def owned_run(connection, identifier, owner, *, lock=False):
    query = select(runs).join(sessions, runs.c.session_id == sessions.c.id).where(
        runs.c.id == identifier, sessions.c.owner_id == owner)
    if lock:
        query = query.with_for_update(of=runs)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise APIError(404, "run_not_found", "Execution run was not found.")
    return row


def submit(session_id, body, key, owner, kind):
    with app_engine().connect() as connection:
        owned_session(connection, session_id, owner)
    toolchain_id = body.toolchain_id if kind == "public" else None
    if toolchain_id is not None:
        try:
            chosen = toolchains.get(toolchain_id)
        except toolchains.ToolchainError:
            raise APIError(422, "toolchain_unknown", "Choose a configured toolchain.") from None
        if not toolchains.image_present(chosen["image"]):
            raise APIError(422, "toolchain_unavailable", "This toolchain image is not installed locally.")

    def create(connection):
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": intent_lock_id(owner, "execution-owner-limit", UUID(int=0))})
        session = owned_session(connection, session_id, owner, lock=True)
        if session["current_workspace_version_id"] != body.workspace_version_id:
            raise APIError(409, "workspace_conflict", "Save and use the current code version first.")
        active = connection.execute(select(runs).where(
            runs.c.session_id == session_id, runs.c.workspace_version_id == body.workspace_version_id,
            runs.c.kind == kind, runs.c.status.in_(("queued", "running")),
        )).mappings().one_or_none()
        if active:
            return run_view(active, body.workspace_version_id)
        count = connection.execute(select(func.count()).select_from(runs.join(sessions, runs.c.session_id == sessions.c.id)).where(
            sessions.c.owner_id == owner, runs.c.status.in_(("queued", "running")),
        )).scalar_one()
        if count >= 3:
            raise APIError(429, "execution_limit", "Wait for queued tasks to finish.")
        workspace = connection.execute(select(workspace_versions).where(
            workspace_versions.c.id == body.workspace_version_id)).mappings().one()
        exercise = exercise_snapshot(connection, session["exercise_id"], session["exercise_version"])
        row = connection.execute(insert(runs).values(
            id=uuid4(), session_id=session_id, workspace_version_id=body.workspace_version_id,
            code_sha256=workspace["code_sha256"], exercise_id=session["exercise_id"],
            exercise_version=session["exercise_version"], kind=kind, toolchain_id=toolchain_id,
            suite_version=exercise["public_test_suite"] if kind == "public" else f"{session['exercise_id']}-verify-v1",
        ).returning(runs)).mappings().one()
        return run_view(row, body.workspace_version_id)

    operation = f"/sessions/{session_id}/{'runs' if kind == 'public' else 'verify'}"
    result = perform_intent(owner, operation, key, body.model_dump(mode="json"), create)
    return JSONResponse(status_code=202, content=result, headers={"Cache-Control": "no-store"})


@router.post("/sessions/{session_id}/runs", status_code=202)
def create_run(session_id: UUID, body: SubmitRun, key: IntentKey, owner: Owner):
    return submit(session_id, body, key, owner, "public")


@router.post("/sessions/{session_id}/verify", status_code=202)
def verify(session_id: UUID, body: SubmitRun, key: IntentKey, owner: Owner):
    return submit(session_id, body, key, owner, "verification")


@router.get("/runs/{run_id}")
def get_run(run_id: UUID, response: Response, owner: Owner):
    response.headers["Cache-Control"] = "no-store"
    with app_engine().connect() as connection:
        row = owned_run(connection, run_id, owner)
        session = owned_session(connection, row["session_id"], owner)
        return with_insights(connection, run_view(row, session["current_workspace_version_id"]), row, {})


@router.get("/sessions/{session_id}/runs")
def list_runs(session_id: UUID, response: Response, owner: Owner,
              limit: int = Query(20, ge=1, le=100), before: UUID | None = None):
    response.headers["Cache-Control"] = "no-store"
    with app_engine().connect() as connection:
        session = owned_session(connection, session_id, owner)
        query = select(runs).where(runs.c.session_id == session_id)
        if before:
            cursor = owned_run(connection, before, owner)
            if cursor["session_id"] != session_id:
                raise APIError(404, "run_not_found", "Cursor was not found.")
            from sqlalchemy import tuple_
            query = query.where(tuple_(runs.c.created_at, runs.c.id) < (cursor["created_at"], cursor["id"]))
        rows = connection.execute(query.order_by(runs.c.created_at.desc(), runs.c.id.desc()).limit(limit + 1)).mappings().all()
        cache = {}
        return {"items": [with_insights(connection, run_view(row, session["current_workspace_version_id"]), row, cache)
                          for row in rows[:limit]],
                "next_cursor": str(rows[limit - 1]["id"]) if len(rows) > limit else None}


@router.post("/runs/{run_id}/cancellation", status_code=202)
def cancel(run_id: UUID, key: IntentKey, owner: Owner):
    with app_engine().connect() as connection:
        owned_run(connection, run_id, owner)

    def request_cancel(connection):
        row = owned_run(connection, run_id, owner, lock=True)
        if row["status"] in ("finished", "failed"):
            raise APIError(409, "terminal_run", "This run already ended.")
        values = {"cancel_requested": True}
        if row["status"] == "queued":
            values.update(status="cancelled", finished_at=func.now())
        updated = connection.execute(update(runs).where(runs.c.id == run_id).values(**values).returning(runs)).mappings().one()
        session = owned_session(connection, row["session_id"], owner)
        return run_view(updated, session["current_workspace_version_id"])
    result = perform_intent(owner, f"/runs/{run_id}/cancellation", key, {}, request_cancel)
    return JSONResponse(status_code=202, content=result, headers={"Cache-Control": "no-store"})
