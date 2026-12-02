"""验证辅导对话、课程回退检索和有界修正，不调用外部服务。"""
import json
from uuid import UUID

from sqlalchemy import delete, func, select
from langgraph.checkpoint.postgres import PostgresSaver

from test_learning import learner, course, start, request
from labguide_api.agent_worker import process_agent_one
from labguide_api.database import checkpoint_url
from labguide_api.model_budget import requests
from labguide_api.nvidia import NvidiaClient
from labguide_api.run_store import claim_run, finalize_run
from labguide_api.tables import execution_runs


PREDICT = "文件有内容但没有换行时，你预测应该输出几行？"


def response(message, citation="S1", question=PREDICT, hypothesis=True):
    return {
        "content": json.dumps({
            "message": message, "citations": [citation], "kind": "hint", "hypothesis": hypothesis,
            "learning": {"stage": "predict", "focus": "EOF 与行的边界",
                         "next_question": question},
        }, ensure_ascii=False),
        "tool_calls": [], "model": "synthetic", "usage": {}, "duration_ms": 1,
    }


def enqueue(session, message):
    created = request("POST", "/sessions/" + session["id"] + "/agent-turns", json={
        "workspace_version_id": session["workspace"]["id"], "message": message,
    })
    assert created.status_code == 202, created.text
    return created.json()


def cleanup(turns, owner, admin):
    with PostgresSaver.from_conn_string(checkpoint_url()) as saver:
        for turn in turns:
            saver.delete_thread(turn["id"])
    with admin.begin() as connection:
        connection.execute(delete(requests).where(requests.c.owner_id == owner))


def test_english_request_has_course_sources_repairs_citation_and_remembers_student(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    captured = []
    def complete(self, messages, **kwargs):
        context = json.loads(messages[1]["content"])
        captured.append(context)
        assert context["sources"]
        assert all(source["id"].startswith("S") for source in context["sources"])
        assert "reference.c" not in json.dumps(context)
        if len(captured) == 1:
            assert kwargs["tools"]
            return response("先比较空文件与只有换行符的文件。你预测两者各有几行？", "invented")
        if len(captured) == 2:
            assert kwargs["tools"] is None
            assert "hint_invalid_citation" in messages[-1]["content"]
            return response("先比较空文件与只有换行符的文件。你预测两者各有几行？")
        history = context["conversation"]
        assert history[-1]["student"] == "I want to know where I got wrong"
        assert "你预测" in history[-1]["tutor"]
        assert history[-1]["learning"]["focus"] == "EOF 与行的边界"
        assert context["student_request"] == "我以为空文件也有一行。"
        return response("空文件没有读到任何内容。先看题目里零行的定义，再比较只含换行的文件。",
                        question="只含一个换行符的文件，按题目定义有几行？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    request("POST", "/sessions/" + session["id"] + "/runs", json={
        "workspace_version_id": session["workspace"]["id"],
    })
    assert finalize_run(claim_run(), "test_failed", {"tests": []})
    turns = []
    try:
        turns.append(enqueue(session, "I want to know where I got wrong"))
        assert process_agent_one()
        first = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert first["status"] == "finished", first
        assert len(captured) == 2
        assert first["result"]["sources"]
        assert first["result"]["citations"][0].startswith("c-file-001@")
        assert any(step["action"] == "answer_check" for step in first["trace"])
        turns.append(enqueue(session, "我以为空文件也有一行。"))
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[-1]["id"]).json()
        assert final["status"] == "finished", final
        assert final["result"]["learning"]["stage"] == "predict"
    finally:
        cleanup(turns, *learner)


def test_tutor_reuses_current_run_when_model_requests_same_test(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    session = start()
    queued = request("POST", "/sessions/" + session["id"] + "/runs", json={
        "workspace_version_id": session["workspace"]["id"],
    }).json()
    assert finalize_run(claim_run(), "test_failed", {"tests": []})
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages)
        if len(calls) == 1:
            return {"content": "", "model": "synthetic", "usage": {}, "duration_ms": 1,
                    "tool_calls": [{"id": "test", "type": "function",
                                    "function": {"name": "run_public_tests", "arguments": "{}"}}]}
        assert json.loads(messages[-1]["content"])["run_id"] == queued["id"]
        return response("运行记录显示还未通过。先预测没有换行的文件应该有几行？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    turns = [enqueue(session, "帮我结合运行结果检查")]
    try:
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        with learner[1].connect() as connection:
            assert connection.execute(select(func.count()).select_from(execution_runs).where(
                execution_runs.c.session_id == UUID(session["id"]))).scalar_one() == 1
    finally:
        cleanup(turns, *learner)


def test_controller_runs_explicit_request_before_asking_model(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages)
        assert messages[-1]["role"] == "tool"
        assert json.loads(messages[-1]["content"])["outcome"] == "test_failed"
        return response("结果显示末尾无换行的输入需要再核对。")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = [enqueue(session, "请先运行当前版本的测试，然后引导我理解。")]
    try:
        assert process_agent_one()
        waiting = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert waiting["status"] == "waiting_tool"
        assert not calls
        assert finalize_run(claim_run(), "test_failed", {"tests": []})
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        assert len(calls) == 1
        assert any(step["action"] == "controller" for step in final["trace"])
    finally:
        cleanup(turns, *learner)


def test_repeated_question_is_repaired_once_then_accepted(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages)
        if len(calls) == 3:
            assert kwargs["tools"] is None
            assert "teaching_repeated_question" in messages[-1]["content"]
            return response("换个例子：比较 `hello` 与 `hello\\n`。", question="hello 与 hello\\n 各有几行？")
        return response("先按题目定义判断行数。")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = []
    try:
        turns.append(enqueue(session, "行是怎么定义的？"))
        assert process_agent_one()
        turns.append(enqueue(session, "我觉得数换行符就行。"))
        assert process_agent_one()
        repaired = request("GET", "/agent-turns/" + turns[-1]["id"]).json()
        assert repaired["status"] == "finished", repaired
        assert len(calls) == 3
        assert repaired["result"]["learning"]["next_question"] == "hello 与 hello\\n 各有几行？"
        assert "teaching_repeated_question" in [step.get("reason") for step in repaired["trace"] if step["action"] == "answer_check"]
        # 修正后的问题再次被逐字重复，且修正额度已用完时：接受回答，而不是让学生收到失败。
        calls.clear()
        def stubborn(self, messages, **kwargs):
            calls.append(messages)
            return response("再试一次。", question="hello 与 hello\\n 各有几行？")
        monkeypatch.setattr(NvidiaClient, "complete", stubborn)
        turns.append(enqueue(session, "还是不懂。"))
        assert process_agent_one()
        accepted = request("GET", "/agent-turns/" + turns[-1]["id"]).json()
        assert accepted["status"] == "finished", accepted
        assert len(calls) == 2
    finally:
        cleanup(turns, *learner)


def test_code_diagnosis_without_current_run_is_marked_hypothesis(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    def complete(self, messages, **kwargs):
        return response("你当前的代码只统计了换行符。", hypothesis=False,
                        question="没有换行的 hello 应该算几行？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = [enqueue(session, "我的思路对吗？")]
    try:
        assert process_agent_one()
        unrun = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert unrun["result"]["hypothesis"] is True
        assert {"action": "answer_check", "reason": "hypothesis_without_run"} in unrun["trace"]
        request("POST", "/sessions/" + session["id"] + "/runs", json={
            "workspace_version_id": session["workspace"]["id"]})
        assert finalize_run(claim_run(), "test_failed", {"tests": []})
        monkeypatch.setattr(NvidiaClient, "complete", lambda self, messages, **kwargs: response(
            "你当前的代码只统计了换行符。", hypothesis=False, question="运行结果里哪个用例失败了？"))
        turns.append(enqueue(session, "那现在呢？"))
        assert process_agent_one()
        observed = request("GET", "/agent-turns/" + turns[-1]["id"]).json()
        assert observed["result"]["hypothesis"] is False
    finally:
        cleanup(turns, *learner)


NEWLINE_REPORT = {"compile": {"exit_code": 0, "stderr": ""}, "tests": [
    {"name": "empty_file", "passed": True, "exit_code": 0, "stdout": "lines=0\n", "stderr": "",
     "expected_stdout": "lines=0\n", "timed_out": False, "output_truncated": False},
    {"name": "unterminated_line", "passed": False, "exit_code": 0, "stdout": "lines=0\n", "stderr": "",
     "expected_stdout": "lines=1\n", "timed_out": False, "output_truncated": False},
]}


def test_runs_api_includes_rule_insights(learner):
    session = start()
    request("POST", "/sessions/" + session["id"] + "/runs", json={"workspace_version_id": session["workspace"]["id"]})
    assert finalize_run(claim_run(), "test_failed", NEWLINE_REPORT)
    run = request("GET", "/sessions/" + session["id"] + "/runs").json()["items"][0]
    codes = [item["code"] for item in run["insights"]]
    assert codes[0] == "pattern" and "count_low_by_1" in codes


def test_auto_review_needs_no_question_uses_one_call_and_runs_once_per_version(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(kwargs)
        context = json.loads(messages[1]["content"])
        assert context["student_request"] is None and context["review_request"]
        assert context["public_execution"]["rule_insights"][0]["code"] == "pattern"
        return response("「末尾无换行」的用例输出 lines=0，期望 lines=1。", hypothesis=False,
                        question="读到文件末尾时，最后一段没有换行的内容有没有被计数？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    request("POST", "/sessions/" + session["id"] + "/runs", json={"workspace_version_id": session["workspace"]["id"]})
    assert finalize_run(claim_run(), "test_failed", NEWLINE_REPORT)
    body = {"workspace_version_id": session["workspace"]["id"], "origin": "auto_review"}
    created = request("POST", "/sessions/" + session["id"] + "/agent-turns", json=body)
    assert created.status_code == 202, created.text
    turns = [created.json()]
    try:
        assert turns[0]["origin"] == "auto_review" and turns[0]["message"].startswith("（自动检查）")
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        assert len(calls) == 1 and calls[0]["tools"] is None
        again = request("POST", "/sessions/" + session["id"] + "/agent-turns", json=body)
        assert again.status_code == 409 and again.json()["error"]["code"] == "auto_review_done"
        empty = request("POST", "/sessions/" + session["id"] + "/agent-turns", json={
            "workspace_version_id": session["workspace"]["id"], "message": "  "})
        assert empty.status_code == 422
    finally:
        cleanup(turns, *learner)


def test_auto_review_without_run_executes_tests_first(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(kwargs)
        assert messages[-1]["role"] == "tool"
        assert json.loads(messages[-1]["content"])["rule_insights"]
        return response("运行结果显示末尾无换行的输入少计一行。", hypothesis=False)
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    created = request("POST", "/sessions/" + session["id"] + "/agent-turns", json={
        "workspace_version_id": session["workspace"]["id"], "origin": "auto_review"})
    turns = [created.json()]
    try:
        assert process_agent_one()
        assert request("GET", "/agent-turns/" + turns[0]["id"]).json()["status"] == "waiting_tool"
        assert finalize_run(claim_run(), "test_failed", NEWLINE_REPORT)
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        assert len(calls) == 1 and calls[0]["tools"] is None
    finally:
        cleanup(turns, *learner)


def test_missing_citation_after_repair_is_shown_as_clarification(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages)
        answer = json.loads(response("先说说你卡在哪一步。", question="你现在卡在读取还是计数？")["content"])
        answer["citations"] = []
        return {**response(""), "content": json.dumps(answer, ensure_ascii=False)}
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = [enqueue(session, "直接给我完整代码吧。")]
    try:
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        assert len(calls) == 2
        assert final["result"]["kind"] == "clarification"
        assert {"action": "answer_check", "reason": "accepted_without_citation"} in final["trace"]
    finally:
        cleanup(turns, *learner)


def test_learner_trace_reports_persistent_issues_regressions_and_unanswered_question(learner, monkeypatch):
    monkeypatch.setenv("LABGUIDE_TUTOR_ENRICHED", "1")
    from labguide_api.database import app_engine
    from labguide_api.learner_context import learner_trace
    session = start()
    failing_empty = {"compile": {"exit_code": 0, "stderr": ""}, "tests": NEWLINE_REPORT["tests"] + [
        {"name": "two_lines", "passed": False, "exit_code": 0, "stdout": "lines=1\n", "stderr": "",
         "expected_stdout": "lines=2\n", "timed_out": False, "output_truncated": False}]}
    for index, report in enumerate([NEWLINE_REPORT, NEWLINE_REPORT, failing_empty]):
        saved = request("PUT", "/sessions/" + session["id"] + "/workspace", json={
            "code": session["workspace"]["code"] + "\n// v" + str(index + 2) + "\n" * (index + 1),
            "expected_workspace_version_id": session["workspace"]["id"]}).json()
        session["workspace"] = saved
        request("POST", "/sessions/" + session["id"] + "/runs", json={"workspace_version_id": saved["id"]})
        assert finalize_run(claim_run(), "test_failed", report)
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    seen = []
    def complete(self, messages, **kwargs):
        context = json.loads(messages[1]["content"])
        seen.append(context["learner_trace"])
        assert context["course"]["examples"][0]["input"]["visible"] == "（空文件）"
        return response("先看末尾没有换行的输入。", question="hello 应该算几行？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    turns = [enqueue(session, "我改了几次还是不对。")]
    try:
        assert process_agent_one()
        trace = seen[0]
        assert trace["versions_saved"] == 4 and trace["current_version"] == 4
        assert trace["persistent_issues"] and trace["persistent_issues"][0]["versions"] == 3
        assert trace["regressed_tests"] == ["two_lines"]
        assert trace["answered_last_tutor_question"] is None
        auto = request("POST", "/sessions/" + session["id"] + "/agent-turns", json={
            "workspace_version_id": session["workspace"]["id"], "origin": "auto_review"})
        turns.append(auto.json())
        assert process_agent_one()
        # 上一轮提问之后学生没有回应，只是触发了自动检查。
        assert seen[1]["answered_last_tutor_question"] is False and seen[1]["student_questions"] == 1
        with app_engine().connect() as connection:
            assert learner_trace(connection, UUID(session["id"]), UUID(session["workspace"]["id"]), [], [])["recent_edits"]
    finally:
        cleanup(turns, *learner)


def test_exercise_brief_is_generated_once_validated_and_cached(learner, monkeypatch):
    monkeypatch.setenv("LABGUIDE_TUTOR_ENRICHED", "1")
    from labguide_api.exercise_brief import briefs
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    monkeypatch.setenv("LABGUIDE_EXERCISE_BRIEFS", "1")
    with learner[1].begin() as connection:
        connection.execute(delete(briefs).where(briefs.c.exercise_id == "c-file-001"))
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages[0]["content"][:20])
        if "出题老师" in messages[0]["content"]:
            assert "reference_code" not in messages[1]["content"] and "private_cases" not in messages[1]["content"]
            return {**response(""), "content": json.dumps({
                "requirements": [{"id": "R1", "text": "空文件输出 lines=0"}, {"id": "R2", "text": "末尾无换行的内容也算一行"}],
                "tests": [{"name": "empty_file", "checks": ["R1"], "why": "空输入"},
                          {"name": "invented", "checks": ["R1"], "why": "不存在的用例应被丢弃"}],
                "uncovered": [{"requirement": "R2", "probe_input": "a↵↵b", "what_to_check": "连续换行"}],
                "pitfalls": ["只数换行符"]}, ensure_ascii=False)}
        context = json.loads(messages[1]["content"])
        assert context["exercise_brief"]["requirements"][1]["id"] == "R2"
        assert [test["name"] for test in context["exercise_brief"]["tests"]] == ["empty_file"]
        assert "未经教师确认" in context["exercise_brief"]["source"]
        return response("先看末尾无换行。", question=f"第 {len(calls)} 个检查问题：hello 有几行？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = [enqueue(session, "这题要求什么？")]
    try:
        assert process_agent_one()
        turns.append(enqueue(session, "再说一遍要求？"))
        assert process_agent_one()
        assert sum("出题老师" in call for call in calls) == 1 and len(calls) == 3
    finally:
        with learner[1].begin() as connection:
            connection.execute(delete(briefs).where(briefs.c.exercise_id == "c-file-001"))
        cleanup(turns, *learner)


def test_completion_claim_after_repair_is_replaced_with_safe_next_step(learner, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "test-only")
    monkeypatch.setenv("LABGUIDE_QUICK_HINTS", "1")
    calls = []
    def complete(self, messages, **kwargs):
        calls.append(messages)
        if len(calls) == 2:
            assert "不要说代码已经完成" in messages[-1]["content"]
        return response("你的代码已经完成了全部要求。", hypothesis=False, question="还有别的问题吗？")
    monkeypatch.setattr(NvidiaClient, "complete", complete)
    session = start()
    turns = [enqueue(session, "我的代码对了吗？")]
    try:
        assert process_agent_one()
        final = request("GET", "/agent-turns/" + turns[0]["id"]).json()
        assert final["status"] == "finished", final
        assert len(calls) == 2
        assert final["result"]["kind"] == "clarification" and "独立验收" in final["result"]["message"]
        reasons = [step.get("reason") for step in final["trace"] if step["action"] == "answer_check"]
        assert reasons == ["hint_unverified_completion", "replaced_unverified_completion"]
        assert "已经完成" in [step for step in final["trace"] if step.get("reason") == "replaced_unverified_completion"][0]["excerpt"]
    finally:
        cleanup(turns, *learner)
