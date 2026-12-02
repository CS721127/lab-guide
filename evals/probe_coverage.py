"""自动探测的确定性覆盖率：不调用模型。

对冻结语料 development+validation 的每份代码，在容器中运行 probes.generate 生成的探测输入，
再用语料自带的独立 Python oracle（dataset_build.expected，仅评测使用，不进入产品）计算正确输出，
统计探测能揭示多少公开用例没有暴露的错误，以及正确代码是否会出现不一致。

运行：.venv/bin/python evals/probe_coverage.py --out docs/reports/probe-coverage-YYYY-MM-DD.json
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/api/src"))
sys.path.insert(0, str(ROOT / "evals"))

from dataset_build import expected  # noqa: E402
from labguide_api.container_runner import run_code  # noqa: E402
from labguide_api.probes import generate  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=f"docs/reports/probe-coverage-{date.today().isoformat()}.json")
    args = parser.parse_args()
    cases = [case for case in json.loads((ROOT / "evals/dataset/cases.json").read_text())
             if case["split"] in ("development", "validation")]
    rows = []
    for case in cases:
        code = (ROOT / "evals/dataset" / case["code_path"]).read_text()
        public = run_code(code, case["public_tests"], reviewed_only=False, warnings_as_errors=False)
        probes = generate(case["public_tests"])
        report = run_code(code, probes, reviewed_only=False, warnings_as_errors=False)
        revealing = []
        for probe, test in zip(probes, report.get("tests", [])):
            try:
                truth = expected(case["family"], probe["input_file"])
            except Exception:  # 输入超出题目约束，oracle 无法给出结论
                truth = None
            if truth is not None and (test["stdout"] != truth or test["exit_code"] != 0):
                revealing.append({"input": probe["input_file"], "program": test["stdout"], "expected": truth,
                                  "exit_code": test["exit_code"]})
        rows.append({"case": case["id"], "family": case["family"], "expected_state": case["expected_state"],
                     "public_passed": public["outcome"] == "passed", "probes": [p["input_file"] for p in probes],
                     "revealing": revealing})
        print(case["id"], "public", public["outcome"], "revealing", len(revealing), flush=True)
    hidden = [row for row in rows if row["expected_state"] != "correct_boundary" and row["public_passed"]]
    correct = [row for row in rows if row["expected_state"] == "correct_boundary"]
    summary = {"cases": len(rows),
               "hidden_bugs": len(hidden), "hidden_bugs_revealed": sum(bool(row["revealing"]) for row in hidden),
               "correct_cases": len(correct), "correct_cases_with_mismatch": sum(bool(row["revealing"]) for row in correct)}
    (ROOT / args.out).write_text(json.dumps({"date": date.today().isoformat(), "summary": summary, "rows": rows},
                                            ensure_ascii=False, indent=2) + "\n")
    print("written", args.out, summary)


if __name__ == "__main__":
    main()
