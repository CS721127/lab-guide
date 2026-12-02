from labguide_api.learner_context import annotate_tests, describe_input


def test_inputs_are_described_so_trailing_newlines_cannot_be_misread():
    terminated = describe_input("a\n")
    assert terminated["visible"] == "a↵"
    assert "末尾有换行" in terminated["facts"] and "1 个换行符 \\n" in terminated["facts"]
    assert "末尾没有换行" in describe_input("a")["facts"]
    assert describe_input("") == {"visible": "（空文件）", "bytes": 0, "facts": ["空文件"]}
    crlf = describe_input("中文\r\n末尾")
    assert "含 1 个回车符 \\r" in crlf["facts"] and crlf["visible"] == "中文␍↵末尾"


def test_annotated_examples_keep_expected_output_visible():
    [example] = annotate_tests([{"name": "input_2", "input_file": "a\n", "expected_stdout": "lines=1\n"}])
    assert example["expected_stdout"] == "lines=1↵" and example["input"]["bytes"] == 2
