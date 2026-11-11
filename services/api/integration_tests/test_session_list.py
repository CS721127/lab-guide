"""最近学习列表需要能区分多次练习：版本号、最后保存时间和当前版本的运行结果。"""
from test_learning import learner, course, start, request
from labguide_api.run_store import claim_run, finalize_run


def test_session_list_reports_progress_of_current_version(learner):
    untouched = start()
    worked = start()
    saved = request("PUT", "/sessions/" + worked["id"] + "/workspace", json={
        "code": worked["workspace"]["code"] + "\n// 第二版\n",
        "expected_workspace_version_id": worked["workspace"]["id"],
    })
    assert saved.status_code == 201, saved.text
    request("POST", "/sessions/" + worked["id"] + "/runs", json={"workspace_version_id": saved.json()["id"]})
    assert finalize_run(claim_run(), "test_failed", {"tests": []})

    listed = request("GET", "/sessions?limit=5")
    assert listed.status_code == 200, listed.text
    items = {item["id"]: item for item in listed.json()["items"]}
    assert items[worked["id"]]["version_sequence"] == 2
    assert items[worked["id"]]["latest_outcome"] == "test_failed"
    assert items[worked["id"]]["updated_at"] >= items[worked["id"]]["created_at"]
    assert items[untouched["id"]]["version_sequence"] == 1
    assert items[untouched["id"]]["latest_outcome"] is None
