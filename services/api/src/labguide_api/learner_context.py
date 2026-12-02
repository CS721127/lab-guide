"""给辅导模型的确定性上下文：读得懂的用例输入，以及从本地学习记录汇总出的学习轨迹。

都在读取时由本地 PostgreSQL 中已有的版本、运行与对话记录计算，不另存副本，也不调用模型。
轨迹描述的是可观察的行为（改了几版、哪些用例一直失败、是否回答了上一轮问题），不是能力判断。
"""
from difflib import SequenceMatcher

from sqlalchemy import select

from labguide_api.run_insights import analyze, input_features
from labguide_api.tables import execution_runs as runs, sessions, workspace_versions


def describe_input(text):
    """把文件内容写成模型不易误读的形式：可见字符、字节数、换行数与末尾是否有换行。"""
    if text == "":
        return {"visible": "（空文件）", "bytes": 0, "facts": ["空文件"]}
    newlines = text.count("\n")
    facts = [f"{len(text.encode('utf-8'))} 字节", f"{newlines} 个换行符 \\n",
             "末尾有换行" if text.endswith("\n") else "末尾没有换行"]
    if "\r" in text:
        facts.append(f"含 {text.count(chr(13))} 个回车符 \\r")
    if "\t" in text:
        facts.append("含制表符")
    facts += sorted(input_features(text) - {"末尾没有换行"})
    return {"visible": text.replace("\r", "␍").replace("\t", "→").replace("\n", "↵"),
            "bytes": len(text.encode("utf-8")), "facts": facts}


def annotate_tests(public_tests):
    return [{"name": test["name"], "input": describe_input(test["input_file"]),
             "expected_stdout": test["expected_stdout"].replace("\n", "↵")} for test in public_tests]


def _changed_lines(before, after):
    matcher = SequenceMatcher(a=before.splitlines(), b=after.splitlines())
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal")


def learner_trace(connection, session_id, current_version_id, previous_turns, public_tests, current_origin="question"):
    """最近的版本、运行与对话行为摘要。previous_turns 为本会话已完成的回合（新到旧）。"""
    session = connection.execute(select(sessions.c.created_at).where(sessions.c.id == session_id)).mappings().one()
    versions = connection.execute(select(workspace_versions.c.id, workspace_versions.c.sequence,
        workspace_versions.c.code, workspace_versions.c.created_at).where(
        workspace_versions.c.session_id == session_id).order_by(workspace_versions.c.sequence)).mappings().all()
    public_runs = connection.execute(select(runs.c.workspace_version_id, runs.c.outcome, runs.c.result,
        runs.c.created_at).where(runs.c.session_id == session_id, runs.c.kind == "public",
        runs.c.status == "finished").order_by(runs.c.created_at)).mappings().all()
    sequence = {row["id"]: row["sequence"] for row in versions}
    history = []
    for row in public_runs[-6:]:
        tests = (row["result"] or {}).get("tests", [])
        history.append({"version": sequence.get(row["workspace_version_id"]), "outcome": row["outcome"],
                        "failed": [test["name"] for test in tests if not test.get("passed")],
                        "issues": sorted({item["code"] for item in analyze(row["result"], public_tests)})})
    # 每个版本取最近一次运行，再从最新版本往前数：同一问题连续出现在几个版本里。
    per_version = {}
    for entry in history:
        per_version[entry["version"]] = entry
    ordered = list(per_version.values())
    persistent, regressions = [], []
    if len(ordered) >= 2:
        shared, streak = set(ordered[-1]["issues"]), 1
        for entry in reversed(ordered[:-1]):
            if not shared & set(entry["issues"]):
                break
            shared &= set(entry["issues"])
            streak += 1
        if streak >= 2:
            persistent = [{"issues": sorted(shared), "versions": streak}]
        regressions = [name for name in ordered[-1]["failed"] if name not in ordered[-2]["failed"]]
    edits = [{"version": current["sequence"], "lines_changed": _changed_lines(previous["code"], current["code"])}
             for previous, current in zip(versions, versions[1:])][-4:]
    questions = [turn for turn in previous_turns if turn.get("origin") != "auto_review"]
    last_tutor = next((turn for turn in previous_turns if (turn.get("result") or {}).get("learning")), None)
    answered = None
    if last_tutor is not None:
        # 本回合是学生提问时，它本身就是回复；自动检查时看学生在上一轮之后有没有回应过。
        newer = [turn for turn in previous_turns if turn["created_at"] > last_tutor["created_at"]]
        answered = current_origin != "auto_review" or any(turn.get("origin") != "auto_review" for turn in newer)
    current = next((row for row in versions if row["id"] == current_version_id), None)
    return {
        "versions_saved": len(versions), "current_version": current["sequence"] if current else None,
        "minutes_since_start": round((versions[-1]["created_at"] - session["created_at"]).total_seconds() / 60, 1) if versions else 0,
        "recent_edits": edits, "recent_runs": history,
        "persistent_issues": persistent, "regressed_tests": regressions,
        "student_questions": len(questions), "auto_reviews": len(previous_turns) - len(questions),
        "answered_last_tutor_question": answered,
        "note": "这是可观察行为的汇总，不是对学生能力的判断。",
    }
