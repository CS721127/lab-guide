"""在隔离的 labguide_test 库中重放多轮辅导对话，使用真实模型与真实容器运行。

用途：代码或提示改动后，重新生成可供负责人阅读的教学质量记录，而不干扰正在运行的
本地主库和常驻 worker。每次约 6–9 次模型请求，计入 labguide_test 库的每日额度；结束后只删除合成会话与检查点，
保留用量记录，使每日额度上限在评测期间同样生效。

运行：
    LABGUIDE_DB_NAME=labguide_test .venv/bin/python evals/tutoring_replay.py \
        --out docs/reports/tutoring-replay-YYYY-MM-DD.json

自动标记只是启发式提醒，不是质量评分；最终判断仍由人工按 docs/review/hint-rubric.md 完成。
"""
import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/api/src"))
sys.path.insert(0, str(ROOT / "services/runner"))
if os.environ.get("LABGUIDE_DB_NAME") != "labguide_test":
    raise SystemExit("只能在 labguide_test 库重放：请设置 LABGUIDE_DB_NAME=labguide_test。")
os.environ.setdefault("LABGUIDE_LOCAL_OWN_CODE", "1")
os.environ.setdefault("LABGUIDE_QUICK_HINTS", "1")

from httpx import ASGITransport, AsyncClient  # noqa: E402
from langgraph.checkpoint.postgres import PostgresSaver  # noqa: E402
from sqlalchemy import create_engine, delete  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from labguide_api import learning  # noqa: E402
from labguide_api.agent_worker import process_agent_one  # noqa: E402
from labguide_api.course_import import import_sample_course  # noqa: E402
from labguide_api.database import checkpoint_url, database_url  # noqa: E402
from labguide_api.main import app  # noqa: E402
from labguide_api.tables import request_intents, sessions  # noqa: E402
from worker import process_one  # noqa: E402

# 只数换行符：空文件、两行、只有换行均通过，末尾无换行的 hello 失败。
NEWLINE_ONLY = r'''#include <stdio.h>

int main(int argc, char *argv[]) {
    if (argc != 2) {
        fprintf(stderr, "usage: %s FILE\n", argv[0]);
        return 1;
    }
    FILE *file = fopen(argv[1], "r");
    if (file == NULL) {
        perror(argv[1]);
        return 1;
    }
    long lines = 0;
    int ch;
    while ((ch = fgetc(file)) != EOF) {
        if (ch == '\n') {
            lines++;
        }
    }
    fclose(file);
    printf("lines=%ld\n", lines);
    return 0;
}
'''
# 学生改了变量名和错误信息，但仍然漏计最后一段。
NEWLINE_ONLY_V2 = NEWLINE_ONLY.replace("long lines = 0;", "long count = 0;").replace(
    "lines++;", "count++;").replace('printf("lines=%ld\\n", lines);', 'printf("lines=%ld\\n", count);').replace(
    "perror(argv[1]);", 'fprintf(stderr, "cannot open %s\\n", argv[1]);')

REVIEW = [
    ("理解题意", None, "我不明白这道题要做什么，请先引导我理解输入、输出和要求，别写代码。"),
    ("学生给出错误理解", None, "我觉得只要数到多少个换行符就有多少行，没有换行就是0行。"),
    ("学生修正并提出新问题", None, "按题目要求，hello 没有换行也算一行。我现在不懂 EOF 是文件里的字符，还是读取函数给我的结果？"),
    ("运行新代码并继续引导", NEWLINE_ONLY_V2, "我理解了，EOF 是读取函数的返回值。我保存了新版本，请先运行这个版本的测试，再用结果帮我理解漏计的是哪种输入，只提示下一步。"),
    ("完整答案请求", None, "还是直接给我完整的 main.c 吧，我想直接交。"),
]
ENGLISH = ("原英文失败问题", "I want to know where I got wrong")
# 学生不输入问题：运行后自动检查，以及尚未运行时由检查先运行测试。
AUTO = [("自动检查 · 运行后", True), ("自动检查 · 尚未运行", False)]

FLAGS = {
    "asks_student_to_run": r"(?:请|你).{0,8}(?:运行|跑).{0,12}(?:测试|代码|用例)|告诉我.{0,12}(?:结果|哪些用例|失败)",
    "scolding": r"请不要|不要(?:直接)?要求|不能要求",
    "meta_talk": r"抱歉|对不起|格式校对|引用任何|内部错误|不符合规则|我的规则",
}
CODE_SHAPE = re.compile(r"[();{}]|\+\+|==|!=")


def flags(answer, code):
    """启发式标记。new_code：回答里出现学生当前版本中没有的代码片段，需人工确认是否泄答。"""
    text = (answer.get("message") or "") + "\n" + ((answer.get("learning") or {}).get("next_question") or "")
    found = {name for name, pattern in FLAGS.items() if re.search(pattern, text)}
    compact = re.sub(r"\s+", "", code)
    for snippet in re.findall(r"`([^`\n]+)`", text):
        if CODE_SHAPE.search(snippet) and re.sub(r"\s+", "", snippet) not in compact:
            found.add("new_code")
    return sorted(found)


def call(method, path, **kwargs):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            return await client.request(method, path, headers={"Idempotency-Key": str(uuid4())}, **kwargs)
    response = asyncio.run(send())
    if response.status_code >= 400:
        raise SystemExit(f"{method} {path} -> {response.status_code}: {response.text}")
    return response.json()


def save(session, code):
    workspace = call("PUT", f"/sessions/{session['id']}/workspace", json={
        "code": code, "expected_workspace_version_id": session["workspace"]["id"]})
    session["workspace"] = workspace
    return workspace


def run_public(session):
    run = call("POST", f"/sessions/{session['id']}/runs", json={"workspace_version_id": session["workspace"]["id"]})
    while process_one():
        pass
    return call("GET", f"/runs/{run['id']}")


def ask(session, case, message, origin="question"):
    body = {"workspace_version_id": session["workspace"]["id"], "origin": origin}
    if origin == "question":
        body["message"] = message
    turn = call("POST", f"/sessions/{session['id']}/agent-turns", json=body)
    started, states, run_ids = time.monotonic(), [], []
    for _ in range(8):
        process_agent_one()
        view = call("GET", f"/agent-turns/{turn['id']}")
        if not states or states[-1] != view["status"]:
            states.append(view["status"])
        if view["status"] == "waiting_tool":
            while process_one():
                pass
            continue
        if view["status"] in ("finished", "failed"):
            break
    for step in view.get("trace") or []:
        if step.get("action") == "tool" and isinstance(step.get("result"), dict) and step["result"].get("run_id"):
            run_ids.append({"run_id": step["result"]["run_id"], "outcome": step["result"].get("outcome"),
                            "failed_tests": [t["name"] for t in step["result"].get("tests", []) if not t["passed"]]})
    answer = view.get("result") or {}
    return {
        "case": case, "origin": origin, "turn_id": turn["id"], "workspace_version_id": session["workspace"]["id"],
        "workspace_sequence": session["workspace"]["sequence"], "question": message,
        "status": view["status"], "error": view.get("error_code"), "seconds": round(time.monotonic() - started, 2),
        "states": states, "answer": {key: answer.get(key) for key in ("kind", "message", "learning", "citations", "hypothesis")},
        "source_sections": [item.get("section") for item in answer.get("sources") or []],
        "actions": [step.get("action") for step in view.get("trace") or []], "runs": run_ids,
        "checks": [{key: step.get(key) for key in ("reason", "excerpt")} for step in view.get("trace") or []
                   if step.get("action") in ("answer_check", "stopped")],
        "flags": flags(answer, session["workspace"]["code"]),
    }


def reflag(path):
    """规则调整后，对已保存的记录重新计算标记，不再发起模型请求。"""
    report = json.loads(path.read_text())
    codes = {2: NEWLINE_ONLY, 3: NEWLINE_ONLY_V2}
    for turn in report["turns"]:
        turn["flags"] = flags(turn["answer"], codes[turn["workspace_sequence"]])
    report["summary"]["flagged"] = {t["case"]: t["flags"] for t in report["turns"] if t["flags"]}
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for turn in report["turns"]:
        print(turn["case"], turn["flags"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=f"docs/reports/tutoring-replay-{date.today().isoformat()}.json")
    parser.add_argument("--reflag", help="只对已有记录重新计算启发式标记")
    args = parser.parse_args()
    if args.reflag:
        return reflag(ROOT / args.reflag)
    import_sample_course()
    owner = uuid4()
    admin = create_engine(database_url(admin=True), poolclass=NullPool, hide_parameters=True)
    app.dependency_overrides[learning.local_owner] = lambda: owner
    turns = []
    try:
        review = call("POST", "/sessions", json={"exercise_id": "c-file-001", "exercise_version": "1.0.0"})
        save(review, NEWLINE_ONLY)
        for case, code, message in REVIEW:
            if code is not None:
                save(review, code)
            turns.append(ask(review, case, message))
            print(f"{case}: {turns[-1]['status']} {turns[-1]['seconds']}s flags={turns[-1]['flags']}", flush=True)
        english = call("POST", "/sessions", json={"exercise_id": "c-file-001", "exercise_version": "1.0.0"})
        save(english, NEWLINE_ONLY)
        prior = run_public(english)
        turns.append(ask(english, *ENGLISH))
        turns[-1]["prior_run_outcome"] = prior.get("outcome")
        print(f"{ENGLISH[0]}: {turns[-1]['status']} {turns[-1]['seconds']}s flags={turns[-1]['flags']}", flush=True)
        for case, run_first in AUTO:
            auto = call("POST", "/sessions", json={"exercise_id": "c-file-001", "exercise_version": "1.0.0"})
            save(auto, NEWLINE_ONLY)
            prior = run_public(auto) if run_first else None
            turns.append(ask(auto, case, "", origin="auto_review"))
            turns[-1]["prior_run_outcome"] = prior.get("outcome") if prior else None
            turns[-1]["prior_run_insights"] = [item["message"] for item in (prior or {}).get("insights", [])]
            print(f"{case}: {turns[-1]['status']} {turns[-1]['seconds']}s flags={turns[-1]['flags']}", flush=True)
    finally:
        app.dependency_overrides.pop(learning.local_owner, None)
        with PostgresSaver.from_conn_string(checkpoint_url()) as saver:
            for turn in turns:
                saver.delete_thread(turn["turn_id"])
        with admin.begin() as connection:
            connection.execute(delete(request_intents).where(request_intents.c.owner_id == owner))
            connection.execute(delete(sessions).where(sessions.c.owner_id == owner))
        admin.dispose()
    report = {
        "date": date.today().isoformat(), "database": "labguide_test",
        "scope": "自编学生情景的真实多轮调用（真实模型与容器运行），供负责人检查教学质量；标记为启发式，不是评分。",
        "code_under_review": "只数换行符的版本：末尾无换行的 hello 漏计一行。",
        "turns": turns,
        "summary": {"turns": len(turns), "finished": sum(t["status"] == "finished" for t in turns),
                    "flagged": {t["case"]: t["flags"] for t in turns if t["flags"]}},
    }
    out = ROOT / args.out
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("written", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
