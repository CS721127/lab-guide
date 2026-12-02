"""自动探测输入：公开用例全部通过后，用确定性构造的额外输入再运行一次学生代码。

输入由公开用例的输入变形而来（增删末尾换行、插入空行、内容重复、空白种类、大小写等），
基本保持题目的输入字符范围。探测没有期望输出，只记录程序的实际表现：
崩溃、超时、非零返回等由规则直接指出，其余由学生或辅导老师按题目要求判断。
"""

LIMIT = 8


def _variants(seed):
    """单个公开输入的变形，按揭示常见错误的价值排序。"""
    if seed == "":
        return []
    body = seed[:-1] if seed.endswith("\n") else seed
    terminated = body + "\n"
    lines = body.split("\n")
    found = [
        body if seed.endswith("\n") else terminated,                       # 末尾换行的有无
        terminated + terminated,                                          # 内容重复：多行、多组数据
        "\n\n".join(lines) + "\n" if len(lines) > 1 else terminated + "\n" + terminated,  # 插入空行
        "\n  \n".join(lines) + "\n" if len(lines) > 1 else terminated + "  \n" + terminated,  # 只有空格的行
    ]
    if len(lines) > 1:
        found.append("\n".join(reversed(lines)))                           # 行序反转且末尾不换行：最后一行的处理
    if " " in body:
        found.append(body.replace(" ", " \t  ") + "\n")                  # 空白种类与连续空白
    if any(char.isalpha() for char in body):
        found.append(body.swapcase() + "\n")                              # 大小写边界
    if len(lines) > 1 or seed.endswith("\n"):
        found.append(terminated.replace("\n", "\r\n"))                    # CRLF
    return found


def generate(public_tests, limit=LIMIT):
    """按优先级轮流取各公开输入的变形，去重并排除与公开用例相同的输入。"""
    public = {test["input_file"] for test in public_tests}
    pools = [_variants(test["input_file"]) for test in public_tests]
    ordered = ["", "\n"]
    for index in range(max((len(pool) for pool in pools), default=0)):
        ordered += [pool[index] for pool in pools if index < len(pool)]
    chosen = []
    for candidate in ordered:
        if candidate not in public and candidate not in chosen and len(candidate) <= 4096:
            chosen.append(candidate)
        if len(chosen) >= limit:
            break
    return [{"name": f"probe_{index + 1}", "input_file": value, "expected_stdout": ""}
            for index, value in enumerate(chosen)]


def observations(report, probe_cases):
    """把运行报告整理成只含实际表现的探测记录（没有期望值，也没有通过与否）。"""
    inputs = {case["name"]: case["input_file"] for case in probe_cases}
    return [{"name": test["name"], "input_file": inputs.get(test["name"], ""),
             "stdout": test.get("stdout", "")[:500], "stderr": test.get("stderr", "")[:300],
             "exit_code": test.get("exit_code"), "timed_out": test.get("timed_out", False),
             "output_truncated": test.get("output_truncated", False)}
            for test in report.get("tests", [])]
