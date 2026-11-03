"""仅在显式指定时运行真实容器检查，不使用宿主编译器执行这些程序。"""
import json
import subprocess

import pytest

from labguide_api.container_runner import IMAGE, OUTPUT_LIMIT, RunnerError, options, run_code
from labguide_api.database import ROOT

CASES = json.loads((ROOT / "data/sample_courses/c_file_io_001/public_tests.json").read_text())


def test_reference_passes_and_bug_fails_real_public_cases():
    reference = (ROOT / "evals/fixtures/c_file_io_001/reference.c").read_bytes().decode()
    correct = run_code(reference, CASES, reviewed_only=False)
    assert correct["outcome"] == "passed", correct
    bug = (ROOT / "evals/fixtures/c_file_io_001/bug_02_newlines_only.c").read_bytes().decode()
    wrong = run_code(bug, CASES)
    assert wrong["outcome"] == "test_failed"
    assert any(item["name"] == "unterminated_line" and not item["passed"] for item in wrong["tests"])


def test_arbitrary_edits_are_not_implicitly_approved():
    with pytest.raises(RunnerError, match="code_review_required"):
        run_code("int main(void) { return 0; }", CASES)


def test_infinite_loop_and_output_flood_are_bounded():
    loop = run_code("int main(void) { for (;;) {} }", CASES[:1], reviewed_only=False)
    assert loop["outcome"] == "time_limit_exceeded"
    flood = run_code('#include <stdio.h>\nint main(void) { for (;;) puts("bounded output"); }', CASES[:1], reviewed_only=False)
    assert flood["outcome"] == "output_limit_exceeded"
    assert len(flood["tests"][0]["stdout"].encode()) <= OUTPUT_LIMIT


def test_uid_network_root_and_mount_restrictions_are_applied():
    command = ["docker", "run", "--rm", *options("labguide-probe-fixed"), IMAGE, "sh", "-ec",
        'id -u; test ! -e /var/run/docker.sock; test ! -e /path/to/home; if touch /outside; then exit 1; fi; test "$(wc -l < /proc/net/route)" -eq 1']
    result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '65534'
