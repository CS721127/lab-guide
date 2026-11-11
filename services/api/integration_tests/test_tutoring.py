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
        assert {"action": "answer_check", "reason": "teaching_repeated_question"} in repaired["trace"]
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
