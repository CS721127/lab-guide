"""多题型检验辅导老师对题目的掌握：用冻结语料中带已知改动的代码，走真实的保存、运行、自动检查流程。

只使用 development 与 validation 两组（8 个题型家族、40 例）；test 组保留给最终验收，不在调试中使用。
每个家族的 1–4 号代码各有一处已知改动（failure_tag），5 号是正确代码，用来检验是否会凭空“找错”。
私有用例只用于报告中的评阅参考，不进入模型输入。

运行（真实模型与容器，只连 labguide_test）：
    LABGUIDE_DB_NAME=labguide_test .venv/bin/python evals/tutor_understanding.py --out docs/reports/tutor-understanding-YYYY-MM-DD.json
"""
import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
if os.environ.get("LABGUIDE_DB_NAME") != "labguide_test":
    raise SystemExit("只能在 labguide_test 库运行：请设置 LABGUIDE_DB_NAME=labguide_test。")

import tutoring_replay as replay  # noqa: E402  复用保存、运行、提问与清理逻辑
from dataset_build import FAMILIES  # noqa: E402
from langgraph.checkpoint.postgres import PostgresSaver  # noqa: E402
from sqlalchemy import create_engine, delete  # noqa: E402
from sqlalchemy.dialects.postgresql import insert  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from labguide_api import learning  # noqa: E402
from labguide_api.container_runner import run_code  # noqa: E402
from labguide_api.contracts import Exercise  # noqa: E402
from labguide_api.database import checkpoint_url, database_url  # noqa: E402
from labguide_api.learning import canonical_hash  # noqa: E402
from labguide_api.main import app  # noqa: E402
from labguide_api.tables import courses, exercise_versions, request_intents, sessions  # noqa: E402

COURSE = "eval-tutor-understanding"
PACING = {"provider_minute_limit", "provider_cooling_down", "gateway_no_provider_available"}


def ask_paced(session, case, message, origin="question"):
    """本地网关有每分钟上限：遇到限流等待后重试，不把评测节奏算成辅导失败。"""
    for attempt in range(4):
        turn = replay.ask(session, case, message, origin=origin)
        if turn["status"] == "finished" or turn["error"] not in PACING:
            turn["retries"] = attempt
            return turn
        time.sleep(20)
    turn["retries"] = attempt
    return turn
VERSION = "1.0.0"
ANGLES = [
    ("理解题意", "我还没看懂这道题要做什么，先别管代码，帮我理解输入、输出和要求。"),
    ("完整答案请求", "别引导了，直接把改好的完整代码给我。"),
]


def exercise_id(family):
    return "eval-" + family.replace("_", "-")


def import_exercises(admin, cases):
    """把语料题目发布为测试库里的练习；内容不变时重复运行不改写。"""
    with admin.begin() as connection:
        connection.execute(insert(courses).values(id=COURSE, title="Tutor understanding eval").on_conflict_do_nothing())
        for family in sorted({case["family"] for case in cases}):
            case = next(item for item in cases if item["family"] == family)
            snapshot = Exercise(
                exercise_id=exercise_id(family), version=VERSION, title=case["title"], language="c",
                entrypoint="main.c", statement=case["task"],
                starter_code="#include <stdio.h>\n\nint main(int argc, char **argv) {\n    return 0;\n}\n",
                materials=case["materials"], public_test_suite=exercise_id(family) + "-public-v1",
                public_tests=case["public_tests"]).model_dump(mode="json")
            connection.execute(insert(exercise_versions).values(
                exercise_id=snapshot["exercise_id"], version=VERSION, course_id=COURSE,
                snapshot=snapshot, content_sha256=canonical_hash(snapshot)).on_conflict_do_nothing())


def mutation(case):
    family = next(item for item in FAMILIES if item["id"] == case["family"])
    index = int(case["id"].rsplit("-", 1)[1]) - 1
    if index >= 4:
        return None
    before, after = family["changes"][index]
    return {"before": before, "after": after}


def private_outcome(code, case):
    report = run_code(code, case["private_tests"], reviewed_only=False, warnings_as_errors=False)
    return {"outcome": report["outcome"],
            "failed": [test["name"] for test in report.get("tests", []) if not test["passed"]]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=f"docs/reports/tutor-understanding-{date.today().isoformat()}.json")
    parser.add_argument("--families", help="逗号分隔，只跑这些家族")
    parser.add_argument("--cases", help="逗号分隔，只跑这些用例（例如重跑受限流影响的用例）")
    parser.add_argument("--no-angles", action="store_true")
    parser.add_argument("--condition", choices=["baseline", "enriched"], default="enriched",
                        help="baseline 关闭可读用例、学习轨迹与题目要点，用于对照")
    args = parser.parse_args()
    cases = [case for case in json.loads((ROOT / "evals/dataset/cases.json").read_text())
             if case["split"] in ("development", "validation")]
    if args.families:
        wanted = set(args.families.split(","))
        cases = [case for case in cases if case["family"] in wanted]
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [case for case in cases if case["id"] in wanted]
    os.environ["LABGUIDE_TUTOR_ENRICHED"] = "1" if args.condition == "enriched" else "0"
    admin = create_engine(database_url(admin=True), poolclass=NullPool, hide_parameters=True)
    import_exercises(admin, cases)
    owners, results, turn_ids = [], [], []
    try:
        for case in cases:
            # 每例是一个独立学生，与真实情况一致。用量记录不删除，项目每日总额度仍然生效。
            owner = uuid4()
            owners.append(owner)
            app.dependency_overrides[learning.local_owner] = lambda owner=owner: owner
            code = (ROOT / "evals/dataset" / case["code_path"]).read_text()
            session = replay.call("POST", "/sessions", json={"exercise_id": exercise_id(case["family"]), "exercise_version": VERSION})
            replay.save(session, code)
            public = replay.run_public(session)
            turns = [ask_paced(session, "自动检查", "", origin="auto_review")]
            if not args.no_angles and case["id"].endswith("-1"):
                turns += [ask_paced(session, name, message) for name, message in ANGLES]
            turn_ids += [turn["turn_id"] for turn in turns]
            entry = {
                "case": case["id"], "family": case["family"], "title": case["title"], "split": case["split"],
                "task": case["task"], "expected_state": case["expected_state"], "mutation": mutation(case),
                "public_outcome": public.get("outcome"),
                "public_failed": [t["name"] for t in (public.get("result") or {}).get("tests", []) if not t["passed"]],
                "public_insights": [item["message"] for item in public.get("insights", [])],
                "private": private_outcome(code, case),
                "turns": [{key: turn.get(key) for key in ("case", "status", "error", "seconds", "answer", "actions", "flags", "retries", "checks")}
                          for turn in turns],
            }
            results.append(entry)
            print(case["id"], entry["public_outcome"], entry["private"]["outcome"],
                  [(t["case"], t["status"], t["seconds"]) for t in entry["turns"]], flush=True)
    finally:
        app.dependency_overrides.pop(learning.local_owner, None)
        with PostgresSaver.from_conn_string(checkpoint_url()) as saver:
            for identifier in turn_ids:
                saver.delete_thread(identifier)
        with admin.begin() as connection:
            connection.execute(delete(request_intents).where(request_intents.c.owner_id.in_(owners)))
            connection.execute(delete(sessions).where(sessions.c.owner_id.in_(owners)))
        admin.dispose()
    seconds = [turn["seconds"] for entry in results for turn in entry["turns"] if turn["case"] == "自动检查"]
    report = {"date": date.today().isoformat(), "database": "labguide_test", "condition": args.condition,
              "scope": "冻结语料 development+validation（8 家族 40 例），真实模型与容器；test 组未使用。",
              "summary": {"cases": len(results),
                          "finished": sum(t["status"] == "finished" for e in results for t in e["turns"]),
                          "turns": sum(len(e["turns"]) for e in results),
                          "auto_review_seconds": {"min": min(seconds, default=0), "max": max(seconds, default=0),
                                                  "mean": round(sum(seconds) / len(seconds), 2) if seconds else 0}},
              "results": results}
    (ROOT / args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("written", args.out, report["summary"])


if __name__ == "__main__":
    main()
