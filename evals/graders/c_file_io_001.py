"""独立验收内容：仅由 worker 导入，不提供给学生检索或模型。"""

def cases():
    return [
        {"name":"private_empty", "input_file":"", "expected_stdout":"lines=0\n"},
        {"name":"private_unterminated", "input_file":"a", "expected_stdout":"lines=1\n"},
        {"name":"private_blank_middle", "input_file":"a\n\nb", "expected_stdout":"lines=3\n"},
        {"name":"private_long", "input_file":"x" * 10000, "expected_stdout":"lines=1\n"},
        {"name":"private_crlf", "input_file":"a\r\nb\r\n", "expected_stdout":"lines=2\n"},
        {"name":"private_bare_cr", "input_file":"a\rb", "expected_stdout":"lines=1\n"},
        {"name":"private_unicode", "input_file":"中文\n第二行", "expected_stdout":"lines=2\n"},
        {"name":"private_no_args", "input_file":"", "expected_stdout":"", "args_mode":"none", "expect_error":True},
        {"name":"private_missing_file", "input_file":"", "expected_stdout":"", "args_mode":"missing", "expect_error":True},
    ]
