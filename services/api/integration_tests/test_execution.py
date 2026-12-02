"""执行链使用真实数据库；所有记录属于随机测试身份。"""
import pytest
from uuid import uuid4

from test_learning import learner, start, request, course


def test_execution_retries_share_one_run_and_stale_source_is_rejected(learner):
    session = start()
    path = f"/sessions/{session['id']}/runs"
    key = uuid4()
    body = {"workspace_version_id": session["workspace"]["id"]}
    first = request("POST", path, key=key, json=body)
    assert first.status_code == 202, first.text
    assert first.json()["status"] == "queued"
    assert request("POST", path, key=key, json=body).json() == first.json()
    assert request("GET", f"/runs/{first.json()['id']}").json()["code_sha256"] == session["workspace"]["code_sha256"]
    assert request("PUT", f"/sessions/{session['id']}/workspace", json={
        "code": "// new version", "expected_workspace_version_id": session["workspace"]["id"],
    }).status_code == 201
    stale = request("POST", path, json=body)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "workspace_conflict"


def test_queue_cancellation_and_inaccessible_run(learner):
    from labguide_api import learning
    from labguide_api.main import app
    session = start()
    created = request("POST", f"/sessions/{session['id']}/runs", json={
        "workspace_version_id": session["workspace"]["id"],
    })
    assert created.status_code == 202, created.text
    run = created.json()
    response = request("POST", f"/runs/{run['id']}/cancellation", json={})
    assert response.status_code == 202
    assert response.json()["status"] == "cancelled"
    app.dependency_overrides[learning.local_owner] = lambda: uuid4()
    assert request("GET", f"/runs/{run['id']}").status_code == 404


def test_local_worker_runs_own_public_source_only(learner, monkeypatch):
    import runpy
    from labguide_api import container_runner
    from labguide_api.database import ROOT

    calls = []
    def compile_source(code, cases, *, reviewed_only, warnings_as_errors, **kwargs):
        calls.append((code, reviewed_only, warnings_as_errors))
        if reviewed_only:
            raise container_runner.RunnerError("code_review_required")
        return {"outcome": "test_failed", "tests": []}

    monkeypatch.setattr(container_runner, "run_code", compile_source)
    worker = runpy.run_path(str(ROOT / "services/runner/worker.py"))
    monkeypatch.setitem(worker["process_one"].__globals__, "verification_cases", lambda *args: [])
    session = start()
    prefix = f"/sessions/{session['id']}"
    code = "int main(void) { return 0; }"
    saved = request("PUT", prefix + "/workspace", json={
        "code": code, "expected_workspace_version_id": session["workspace"]["id"],
    })
    assert saved.status_code == 201
    version = {"workspace_version_id": saved.json()["id"]}

    monkeypatch.delenv("LABGUIDE_LOCAL_OWN_CODE", raising=False)
    assert not request("GET", f"/runtime/capabilities?session_id={session['id']}").json()["arbitrary_execution_enabled"]
    restricted = request("POST", prefix + "/runs", json=version).json()
    assert worker["process_one"]()
    assert request("GET", f"/runs/{restricted['id']}").json()["error_code"] == "code_review_required"

    monkeypatch.setenv("LABGUIDE_LOCAL_OWN_CODE", "1")
    assert request("GET", f"/runtime/capabilities?session_id={session['id']}").json()["arbitrary_execution_enabled"]
    local = request("POST", prefix + "/runs", json=version).json()
    assert worker["process_one"]()
    assert request("GET", f"/runs/{local['id']}").json()["outcome"] == "test_failed"
    private = request("POST", prefix + "/verify", json=version).json()
    assert worker["process_one"]()
    assert request("GET", f"/runs/{private['id']}").json()["error_code"] == "code_review_required"
    assert calls == [(code, True, True), (code, False, False), (code, True, True)]


def test_worker_attempt_expiry_fences_late_result_and_preserves_historical_binding(learner):
    from sqlalchemy import text, update
    from labguide_api.run_store import claim_run, finalize_run
    from labguide_api.tables import execution_runs
    session = start()
    created = request("POST", f"/sessions/{session['id']}/runs", json={
        "workspace_version_id": session["workspace"]["id"],
    })
    assert created.status_code == 202
    first = claim_run()
    assert str(first["id"]) == created.json()["id"]
    assert claim_run() is None
    _, admin = learner
    with admin.begin() as connection:
        connection.execute(update(execution_runs).where(execution_runs.c.id == first["id"]).values(
            lease_expires_at=text("now() - INTERVAL '1 second'")))
    assert finalize_run(first, "passed", {"message": "late"}) is False
    second = claim_run()
    assert second["attempt"] == 2
    assert second["attempt_id"] != first["attempt_id"]
    request("PUT", f"/sessions/{session['id']}/workspace", json={
        "code": "// changed", "expected_workspace_version_id": session["workspace"]["id"],
    })
    assert finalize_run(second, "passed", {"passed": True}) is True
    assert finalize_run(first, "test_failed") is False
    final = request("GET", f"/runs/{first['id']}").json()
    assert final["outcome"] == "passed" and final["is_current"] is False


def test_verification_never_publishes_private_result_fields(learner):
    from labguide_api.run_store import claim_run, finalize_run
    session=start()
    created=request('POST',f"/sessions/{session['id']}/verify",json={'workspace_version_id':session['workspace']['id']})
    assert created.status_code==202
    claimed=claim_run()
    assert finalize_run(claimed,'test_failed',{'stdout':'private-sentinel','tests':[{'expected_stdout':'private-sentinel'}]})
    response=request('GET',f"/runs/{claimed['id']}")
    assert 'private-sentinel' not in response.text
    assert set(response.json()['result']) == {'passed','summary'}


def test_owner_limit_holds_across_concurrent_sessions(learner):
    import asyncio
    from httpx import ASGITransport,AsyncClient
    from labguide_api.main import app
    learning_sessions=[start() for _ in range(4)]
    async def send():
        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://127.0.0.1') as client:
            return await asyncio.gather(*[client.post(f"/sessions/{item['id']}/runs",
                headers={'Idempotency-Key':str(uuid4())},json={'workspace_version_id':item['workspace']['id']}) for item in learning_sessions])
    responses=asyncio.run(send())
    assert sorted(item.status_code for item in responses)==[202,202,202,429]


def test_public_run_records_chosen_toolchain_and_verification_uses_default(learner):
    from labguide_api import toolchains
    session = start()
    workspace = session["workspace"]["id"]
    unknown = request("POST", f"/sessions/{session['id']}/runs", json={"workspace_version_id": workspace, "toolchain_id": "nope"})
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "toolchain_unknown"
    if not toolchains.image_present(toolchains.get("gcc16-c99")["image"]):
        pytest.skip("本机没有 GCC 16.2 镜像")
    chosen = request("POST", f"/sessions/{session['id']}/runs", json={"workspace_version_id": workspace, "toolchain_id": "gcc16-c99"})
    assert chosen.status_code == 202, chosen.text
    assert chosen.json()["toolchain_id"] == "gcc16-c99"
    verify = request("POST", f"/sessions/{session['id']}/verify", json={"workspace_version_id": workspace, "toolchain_id": "gcc16-c99"})
    assert verify.status_code == 202, verify.text
    assert verify.json()["toolchain_id"] is None
    capabilities = request("GET", "/runtime/capabilities").json()
    assert any(item["id"] == "gcc16-c99" and item["available"] for item in capabilities["toolchains"])


def test_probe_observations_are_attached_and_flagged(learner):
    from labguide_api.run_store import attach_probes, claim_run, finalize_run
    session = start()
    run = request("POST", f"/sessions/{session['id']}/runs", json={"workspace_version_id": session["workspace"]["id"]}).json()
    claimed = claim_run()
    assert finalize_run(claimed, "passed", {"compile": {"exit_code": 0, "stderr": ""}, "probes_pending": True, "tests": [
        {"name": "empty_file", "passed": True, "exit_code": 0, "stdout": "lines=0\n", "stderr": "",
         "expected_stdout": "lines=0\n", "timed_out": False, "output_truncated": False}]})
    assert attach_probes(claimed["id"], [{"name": "probe_1", "input_file": "a\n\nb", "stdout": "", "stderr": "",
                                          "exit_code": 139, "timed_out": False, "output_truncated": False}])
    viewed = request("GET", f"/runs/{run['id']}").json()
    assert "probes_pending" not in viewed["result"] and viewed["result"]["probes"][0]["exit_code"] == 139
    assert viewed["insights"][0]["code"] == "probe_signal"
