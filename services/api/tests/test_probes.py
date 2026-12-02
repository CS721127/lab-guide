from labguide_api.probes import generate, observations
from labguide_api.run_insights import probe_insights

PUBLIC = [{"name": "empty", "input_file": "", "expected_stdout": "lines=0\n"},
          {"name": "two", "input_file": "abc\nx\n", "expected_stdout": "max=3\n"}]


def test_probes_are_deterministic_new_and_bounded():
    first = generate(PUBLIC)
    assert first == generate(PUBLIC) and len(first) <= 8
    inputs = [probe["input_file"] for probe in first]
    assert "" not in inputs and "abc\nx\n" not in inputs
    assert {"abc\nx", "x\nabc", "abc\n\nx\n", "abc\n  \nx\n"} <= set(inputs)
    assert all(probe["name"].startswith("probe_") for probe in first)


def test_observations_and_insights_only_flag_input_independent_problems():
    cases = generate(PUBLIC)[:3]
    report = {"tests": [
        {"name": cases[0]["name"], "stdout": "max=0\n", "stderr": "", "exit_code": 0, "timed_out": False},
        {"name": cases[1]["name"], "stdout": "", "stderr": "", "exit_code": 139, "timed_out": False},
        {"name": cases[2]["name"], "stdout": "", "stderr": "", "exit_code": 0, "timed_out": True}]}
    found = probe_insights(observations(report, cases))
    assert {item["code"] for item in found} == {"probe_signal", "probe_timeout"}
    assert all("如果这个输入符合题目要求" in item["message"] for item in found)
