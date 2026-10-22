"""Real PostgreSQL transactions and HTTP routes; use unique synthetic owners only."""

import asyncio
from hashlib import sha256
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import create_engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.pool import NullPool

from labguide_api import learning
from labguide_api import course_import
from labguide_api.course_import import import_sample_course
from labguide_api.database import app_engine, database_url
from labguide_api.errors import APIError
from labguide_api.main import app
from labguide_api.tables import request_intents, sessions, workspace_versions


CREATE = {"exercise_id": "c-file-001", "exercise_version": "1.0.0"}


def request(method, path, *, key=None, **kwargs):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            headers = {"Idempotency-Key": str(key or uuid4())}
            return await client.request(method, path, headers=headers, **kwargs)
    return asyncio.run(send())


@pytest.fixture(scope="module", autouse=True)
def course():
    import_sample_course()


@pytest.fixture
def learner():
    owner = uuid4()
    admin = create_engine(database_url(admin=True), poolclass=NullPool, hide_parameters=True)
    app.dependency_overrides[learning.local_owner] = lambda: owner
    try:
        yield owner, admin
    finally:
        app.dependency_overrides.pop(learning.local_owner, None)
        with admin.begin() as connection:
            connection.execute(delete(request_intents).where(request_intents.c.owner_id == owner))
            connection.execute(delete(sessions).where(sessions.c.owner_id == owner))
        admin.dispose()


def start():
    response = request("POST", "/sessions", json=CREATE)
    assert response.status_code == 201, response.text
    return response.json()


def versions(session_id):
    with app_engine().connect() as connection:
        return connection.execute(select(workspace_versions).where(
            workspace_versions.c.session_id == session_id,
        ).order_by(workspace_versions.c.sequence)).mappings().all()


def test_create_replays_original_session_and_restores_it(learner):
    key = uuid4()
    first = request("POST", "/sessions", key=key, json=CREATE)
    assert first.status_code == 201, first.text
    session = first.json()
    replay = request("POST", "/sessions", key=key, json=CREATE)
    assert replay.status_code == 201
    assert replay.json() == session
    restored = request("GET", f"/sessions/{session['id']}")
    assert restored.json() == session
    assert restored.headers["cache-control"] == "no-store"
    assert session["workspace"]["sequence"] == 1
    assert session["workspace"]["code"] == session["exercise"]["starter_code"]
    assert "owner_id" not in session
    assert len(session["exercise"]["public_tests"]) == 5
    assert "reference.c" not in restored.text
    assert len(versions(session["id"])) == 1


def test_exact_source_versions_and_late_retry_do_not_rewind_current_code(learner):
    session = start()
    path = f"/sessions/{session['id']}/workspace"
    original = session["workspace"]
    code = "// 中文；保留空格  \r\nint main(void) { return 0; }\r\n"
    body = {"code": code, "expected_workspace_version_id": original["id"]}
    key = uuid4()
    saved = request("PUT", path, key=key, json=body)
    assert saved.status_code == 201, saved.text
    version_two = saved.json()
    assert version_two["code"] == code
    assert version_two["code_sha256"] == sha256(code.encode("utf-8")).hexdigest()
    newer = request("PUT", path, json={
        "code": "", "expected_workspace_version_id": version_two["id"],
    })
    assert newer.status_code == 201
    assert newer.json()["sequence"] == 3
    late_retry = request("PUT", path, key=key, json=body)
    assert late_retry.status_code == 201
    assert late_retry.json() == version_two
    # Dispose pooled connections to prove the next read comes from durable data.
    app_engine().dispose()
    restored = request("GET", f"/sessions/{session['id']}").json()
    assert restored["workspace"] == newer.json()
    history = versions(session["id"])
    assert [row["code"] for row in history] == [original["code"], code, ""]


def test_key_reuse_with_different_payload_is_a_conflict(learner):
    key = uuid4()
    first = request("POST", "/sessions", key=key, json=CREATE)
    assert first.status_code == 201
    different = request("POST", "/sessions", key=key,
        json={**CREATE, "exercise_version": "2.0.0"})
    assert different.status_code == 409
    assert different.json()["error"]["code"] == "idempotency_conflict"
    session = first.json()
    path = f"/sessions/{session['id']}/workspace"
    body = {"code": "one", "expected_workspace_version_id": session["workspace"]["id"]}
    key = uuid4()
    assert request("PUT", path, key=key, json=body).status_code == 201
    conflict = request("PUT", path, key=key, json={**body, "code": "two"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"
    assert len(versions(session["id"])) == 2


def test_two_editors_from_one_base_cannot_overwrite_each_other(learner):
    session = start()
    path = f"/sessions/{session['id']}/workspace"
    base = session["workspace"]["id"]

    async def parallel_saves():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            return await asyncio.gather(*[
                client.put(path, headers={"Idempotency-Key": str(uuid4())}, json={
                    "code": code, "expected_workspace_version_id": base,
                }) for code in ("editor A", "editor B")
            ])

    responses = asyncio.run(parallel_saves())
    assert sorted(response.status_code for response in responses) == [201, 409]
    winner = next(response.json() for response in responses if response.status_code == 201)
    loser = next(response for response in responses if response.status_code == 409)
    assert loser.json()["error"]["code"] == "workspace_conflict"
    restored = request("GET", f"/sessions/{session['id']}").json()
    assert restored["workspace"] == winner
    assert len(versions(session["id"])) == 2


def test_concurrent_duplicate_saves_have_one_effect(learner):
    session = start()
    path = f"/sessions/{session['id']}/workspace"
    key = uuid4()
    body = {"code": "one intent", "expected_workspace_version_id": session["workspace"]["id"]}

    async def duplicate():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            return await asyncio.gather(*[
                client.put(path, headers={"Idempotency-Key": str(key)}, json=body) for _ in range(2)
            ])

    responses = asyncio.run(duplicate())
    assert any(response.status_code == 201 for response in responses)
    for response in responses:
        assert response.status_code in (201, 409), response.text
        if response.status_code == 409:
            assert response.json()["error"]["code"] == "request_in_progress"
    final = request("PUT", path, key=key, json=body)
    assert final.status_code == 201
    for response in responses:
        if response.status_code == 201:
            assert response.json() == final.json()
    assert len(versions(session["id"])) == 2


def test_in_flight_key_returns_retry_guidance_without_creating_a_session(learner):
    owner, admin = learner
    key = uuid4()
    with admin.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {
            "key": learning.intent_lock_id(owner, "/sessions", key),
        })
        response = request("POST", "/sessions", key=key, json=CREATE)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "request_in_progress"
        assert response.headers["retry-after"] == "1"
        count = connection.execute(select(func.count()).select_from(sessions).where(
            sessions.c.owner_id == owner)).scalar_one()
        assert count == 0
    assert request("POST", "/sessions", key=key, json=CREATE).status_code == 201


def test_owner_is_checked_on_read_write_and_replay(learner):
    session = start()
    path = f"/sessions/{session['id']}/workspace"
    key = uuid4()
    body = {"code": "private code sentinel", "expected_workspace_version_id": session["workspace"]["id"]}
    assert request("PUT", path, key=key, json=body).status_code == 201
    app.dependency_overrides[learning.local_owner] = lambda: uuid4()
    for response in (request("GET", f"/sessions/{session['id']}"),
                     request("PUT", path, key=key, json=body)):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "session_not_found"
        assert "private code sentinel" not in response.text


def test_failed_transaction_leaves_no_partial_session_or_used_key(learner, monkeypatch):
    owner, admin = learner
    original = learning.save_version

    def crash_after_insert(*args, **kwargs):
        original(*args, **kwargs)
        raise APIError(503, "temporary_failure", "Synthetic transaction failure.")

    key = uuid4()
    with monkeypatch.context() as context:
        context.setattr(learning, "save_version", crash_after_insert)
        response = request("POST", "/sessions", key=key, json=CREATE)
        assert response.status_code == 503
    with admin.connect() as connection:
        for table in (sessions, request_intents):
            assert connection.execute(select(func.count()).select_from(table).where(
                table.c.owner_id == owner)).scalar_one() == 0
    assert request("POST", "/sessions", key=key, json=CREATE).status_code == 201


def test_application_cannot_modify_or_delete_saved_source(learner):
    session = start()
    for statement in (update(workspace_versions).where(workspace_versions.c.id == session["workspace"]["id"])
                      .values(code="changed"),
                      delete(workspace_versions).where(workspace_versions.c.id == session["workspace"]["id"])):
        with app_engine().begin() as connection:
            with pytest.raises(ProgrammingError) as failure:
                connection.execute(statement)
            assert failure.value.orig.sqlstate == "42501"


def test_unknown_exercise_does_not_create_a_session(learner):
    response = request("POST", "/sessions", json={**CREATE, "exercise_version": "missing"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "exercise_not_found"
    owner, admin = learner
    with admin.connect() as connection:
        assert connection.execute(select(func.count()).select_from(sessions).where(
            sessions.c.owner_id == owner)).scalar_one() == 0


@pytest.mark.parametrize("code", ["x" * 65536, "中" * 21845 + "x"], ids=["ascii", "multibyte"])
def test_exact_64_kib_boundary_is_accepted(learner, code):
    session = start()
    response = request("PUT", f"/sessions/{session['id']}/workspace", json={
        "code": code, "expected_workspace_version_id": session["workspace"]["id"],
    })
    assert response.status_code == 201
    assert response.json()["code"] == code
    assert response.json()["code_sha256"] == sha256(code.encode("utf-8")).hexdigest()


def test_session_pointer_cannot_reference_another_sessions_source(learner):
    first, second = start(), start()
    with pytest.raises(IntegrityError) as failure:
        with app_engine().begin() as connection:
            connection.execute(update(sessions).where(sessions.c.id == first["id"]).values(
                current_workspace_version_id=second["workspace"]["id"],
            ))
    assert failure.value.orig.sqlstate == "23503"
    assert request("GET", f"/sessions/{first['id']}").json()["workspace"] == first["workspace"]


def test_course_import_is_repeatable_but_cannot_rewrite_published_content(learner, monkeypatch):
    result = import_sample_course()
    assert result["status"] == "unchanged"
    course_id, snapshot = course_import.build_sample_snapshot()
    changed = {**snapshot, "title": "Changed published title"}
    monkeypatch.setattr(course_import, "build_sample_snapshot", lambda: (course_id, changed))
    with pytest.raises(ValueError, match="Publish a new version"):
        import_sample_course()
    restored = request("GET", "/exercises/c-file-001/versions/1.0.0")
    assert restored.status_code == 200
    assert restored.json() == snapshot
