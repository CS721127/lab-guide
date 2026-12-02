from labguide_api.run_insights import analyze, input_features

CASES = [
    {"name": "empty_file", "input_file": "", "expected_stdout": "lines=0\n"},
    {"name": "unterminated_line", "input_file": "hello", "expected_stdout": "lines=1\n"},
    {"name": "terminated_line", "input_file": "hello\n", "expected_stdout": "lines=1\n"},
    {"name": "two_lines", "input_file": "hello\nworld\n", "expected_stdout": "lines=2\n"},
    {"name": "blank_line", "input_file": "\n", "expected_stdout": "lines=1\n"},
]


def case_result(name, stdout, passed=False, stderr="", exit_code=0, **extra):
    expected = next(case["expected_stdout"] for case in CASES if case["name"] == name)
    return {"name": name, "stdout": stdout, "stderr": stderr, "exit_code": exit_code, "passed": passed,
            "expected_stdout": expected, "timed_out": False, "output_truncated": False, **extra}


def report(*tests, stderr=""):
    return {"compile": {"exit_code": 0, "stderr": stderr}, "tests": list(tests)}


def test_newline_only_counter_points_at_unterminated_input_and_off_by_one():
    found = analyze(report(
        case_result("empty_file", "lines=0\n", True), case_result("unterminated_line", "lines=0\n"),
        case_result("terminated_line", "lines=1\n", True), case_result("two_lines", "lines=2\n", True),
        case_result("blank_line", "lines=1\n", True)), CASES)
    assert found[0]["code"] == "pattern" and "末尾没有换行" in found[0]["message"]
    assert {"code": "count_low_by_1", "message": "格式正确，但数值比期望少 1。", "cases": ["unterminated_line"]} in found


def test_starter_code_reports_missing_stdout_with_stderr_once_for_all_cases():
    tests = [case_result(case["name"], "", stderr="Line counting is not implemented yet.\n", exit_code=1) for case in CASES]
    found = analyze(report(*tests), CASES)
    assert len(found) == 1
    assert found[0]["code"] == "no_stdout" and "stderr" in found[0]["message"]
    assert len(found[0]["cases"]) == 5


def test_compile_error_and_warning_lines_are_located():
    error = analyze({"compile": {"exit_code": 1, "stderr":
        "/tmp/main.c:7:15: error: expected ';' before 'return'\n"}, "tests": []}, CASES)
    assert error == [{"code": "compile_error", "line": 7,
                      "message": "第 7 行编译错误：expected ';' before 'return' 可能漏写了分号。"}]
    warning = analyze(report(case_result("empty_file", "lines=0\n", True), stderr=
        "/tmp/main.c:12:16: warning: comparison is always false due to limited range of data type [-Wtype-limits]\n"), CASES)
    assert warning[0]["code"] == "compile_warning" and "char" in warning[0]["message"]


def test_crashes_timeouts_and_formatting_are_classified():
    found = {item["code"] for item in analyze(report(
        case_result("empty_file", "", exit_code=139), case_result("two_lines", "", timed_out=True),
        case_result("terminated_line", "lines=1"), case_result("blank_line", "Lines: 1\n"),
        case_result("unterminated_line", "lines=1\n", stderr="debug\n")), CASES)}
    assert {"signal_139", "timeout", "missing_newline", "format", "stderr_on_success"} <= found


def test_all_passing_has_no_findings_and_features_are_generic():
    assert analyze(report(*(case_result(case["name"], case["expected_stdout"], True) for case in CASES)), CASES) == []
    assert input_features("") == {"空文件"}
    assert input_features("a\n\nb") == {"末尾没有换行", "包含空行", "多行内容"}


def test_constant_output_and_unused_arguments_are_explained_in_task_terms():
    tests = [case_result(case["name"], "lines=0\n", case["expected_stdout"] == "lines=0\n") for case in CASES]
    found = analyze(report(*tests, stderr=
        "/tmp/main.c:3:14: warning: unused parameter 'argc' [-Wunused-parameter]\n"
        "/tmp/main.c:3:26: warning: unused parameter 'argv' [-Wunused-parameter]\n"), CASES)
    codes = [item["code"] for item in found]
    assert codes[0] == "constant_output" and "lines=0" in found[0]["message"]
    assert codes[-1] == "unused_arguments" and codes.count("unused_arguments") == 1
