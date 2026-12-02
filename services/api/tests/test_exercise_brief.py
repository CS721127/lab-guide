import json

import pytest

from labguide_api.exercise_brief import parse
from labguide_api.nvidia import ModelError

TESTS = [{"name": "input_1", "input_file": "", "expected_stdout": "lines=0\n"}]


def test_brief_keeps_only_real_tests_requirements_and_code_free_probes():
    content = json.dumps({
        "requirements": [{"id": "R1", "text": "空文件输出 lines=0"}, {"id": "R2", "text": "末尾无换行也算一行"}],
        "tests": [{"name": "input_1", "checks": ["R1"], "why": "空输入"},
                  {"name": "input_9", "checks": ["R1"], "why": "不存在"},
                  {"name": "input_1", "checks": ["R7"], "why": "要求不存在"}],
        "uncovered": [{"requirement": "R2", "probe_input": "a", "what_to_check": "末尾无换行"},
                      {"requirement": "R2", "probe_input": "int main(){}", "what_to_check": "代码"},
                      {"requirement": "R9", "probe_input": "b", "what_to_check": "要求不存在"}],
        "pitfalls": ["只数换行符"]}, ensure_ascii=False)
    brief = parse("```json\n" + content + "\n```", TESTS)
    assert [test["name"] for test in brief["tests"]] == ["input_1"] and brief["tests"][0]["checks"] == ["R1"]
    assert [probe["probe_input"] for probe in brief["uncovered"]] == ["a"]


@pytest.mark.parametrize("content", ["不是 JSON", json.dumps({"requirements": [{"id": "R1", "text": "只有一条"}], "tests": []})])
def test_malformed_or_too_thin_brief_is_rejected(content):
    with pytest.raises(ModelError, match="brief_invalid_format"):
        parse(content, TESTS)
