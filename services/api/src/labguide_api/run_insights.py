"""不调用模型的运行诊断。

只根据编译输出、公开用例的期望与实际输出、退出码和输入特征，指出“观察到了什么”和
“常见原因”，不给出修改后的代码。结果用于运行面板，也作为可靠观察交给辅导模型。
"""
import re

LOCATION = re.compile(r"^(?:\S*/)?main\.c:(\d+):(?:\d+:)? (error|warning): (.+)$", re.MULTILINE)
COMPILE_HINTS = [
    (r"expected ';'", "可能漏写了分号。"),
    (r"undeclared", "用到了没有声明的名字：检查拼写，或是否缺少对应的 #include。"),
    (r"implicit declaration of function", "调用的函数没有声明，通常是缺少头文件。"),
    (r"comparison is always (?:true|false)|due to limited range", "比较结果恒定：例如用 char 保存 fgetc 的返回值再和 EOF 比较。"),
    (r"may be used uninitialized|is used uninitialized", "变量可能在赋值前就被使用。"),
    (r"control reaches end of non-void function", "函数的某些路径没有返回值。"),
    (r"format '%\w+' expects|format .* expects", "printf/scanf 的格式符与参数类型不匹配。"),
    (r"unused variable|unused parameter", "有声明了但没有使用的变量或参数。"),
    (r"incompatible pointer|makes (?:pointer|integer) from", "指针与整数或不同指针类型混用。"),
]
SIGNALS = {
    139: "程序因段错误退出（访问了无效内存）。常见原因：没有检查 fopen 是否返回 NULL、数组越界，或 argv 下标超出范围。",
    134: "程序异常终止（abort 或 assert 失败）。",
    136: "程序因算术错误退出，例如除以零。",
    137: "程序被强制结束，可能占用内存过多或运行太久。",
}


def _show(text):
    return text.replace("\n", "↵") if text else "（无输出）"


def input_features(text):
    """输入文件的通用特征，用来找出“失败的用例有什么共同点”。"""
    if text == "":
        return {"空文件"}
    features = set()
    if not text.endswith("\n"):
        features.add("末尾没有换行")
    if text.startswith("\n") or "\n\n" in text:
        features.add("包含空行")
    if text.count("\n") + (not text.endswith("\n")) >= 2:
        features.add("多行内容")
    return features


def compile_insights(stderr, failed):
    found = []
    unused_arguments = False
    for line, level, text in LOCATION.findall(stderr or ""):
        if level != ("error" if failed else "warning"):
            continue
        if re.search(r"unused parameter '(?:argc|argv)'", text):
            # 题目通过命令行参数给出文件名；没有用到 argv 往往说明还没读取指定文件。
            if not unused_arguments:
                found.append({"code": "unused_arguments", "line": int(line), "message":
                    f"第 {line} 行：程序没有使用命令行参数 argc/argv，而文件名正是从命令行参数传入的。"})
            unused_arguments = True
            continue
        hint = next((advice for pattern, advice in COMPILE_HINTS if re.search(pattern, text)), "")
        found.append({"code": "compile_" + level, "line": int(line),
                      "message": f"第 {line} 行{'编译错误' if failed else '编译警告'}：{text}" + (f" {hint}" if hint else "")})
    return found[:3]


def case_finding(test, case):
    """单个失败用例最可能的原因；返回 (分类代码, 说明)。"""
    expected, actual, stderr, code = test["expected_stdout"], test.get("stdout", ""), test.get("stderr", ""), test.get("exit_code", 0)
    if case and case.get("expect_error"):
        return "error_path", "无法打开文件时，应向 stderr 说明错误并返回非零，标准输出保持为空。"
    if test.get("timed_out"):
        return "timeout", "运行超时：可能陷入死循环，或程序在等待键盘输入，而不是读取命令行给出的文件。"
    if test.get("memory_limit_exceeded"):
        return "memory", "超出内存限制：检查是否一次性申请了过大的缓冲区，或循环中不断申请内存。"
    if code in SIGNALS:
        return f"signal_{code}", SIGNALS[code]
    if test.get("output_truncated"):
        return "output_flood", "输出过长：可能在循环里反复打印。"
    if actual == "" and expected:
        where = "错误输出里有内容，结果可能写到了 stderr，或程序走进了错误分支。" if stderr else "程序可能提前返回了。"
        return "no_stdout", "标准输出是空的。" + where
    if code != 0:
        return "exit_code", f"程序返回 {code}，成功完成时应返回 0。"
    if stderr:
        return "stderr_on_success", "成功的情况下错误输出应为空，调试信息请在提交前去掉。"
    if actual.rstrip("\n") == expected.rstrip("\n"):
        missing = expected.endswith("\n") and not actual.endswith("\n")
        return ("missing_newline" if missing else "extra_newline"), \
            ("输出末尾缺少换行符。" if missing else "输出末尾多了换行符。")
    if actual.split() == expected.split():
        return "spacing", "内容一致，只是空格或换行的位置不同。"
    want, got = re.findall(r"-?\d+", expected), re.findall(r"-?\d+", actual)
    if re.sub(r"-?\d+", "#", expected) == re.sub(r"-?\d+", "#", actual) and want and len(want) == len(got):
        difference = int(got[0]) - int(want[0])
        if difference == -1:
            return "count_low_by_1", "格式正确，但数值比期望少 1。"
        if difference == 1:
            return "count_high_by_1", "格式正确，但数值比期望多 1。"
        return "count_mismatch", f"格式正确，但数值不同：期望 {want[0]}，实际 {got[0]}。"
    return "format", f"输出格式与期望不一致：期望 {_show(expected)}，实际 {_show(actual)}。"


def probe_insights(observations):
    """探测没有期望输出，只指出与输入无关就一定有问题的表现：崩溃、超时、非零返回、成功时写 stderr。"""
    groups = {}
    for probe in observations:
        if probe.get("timed_out"):
            code, text = "probe_timeout", "运行超时"
        elif probe.get("exit_code") in SIGNALS:
            code, text = "probe_signal", SIGNALS[probe["exit_code"]]
        elif probe.get("exit_code"):
            code, text = "probe_exit_code", f"程序返回 {probe['exit_code']}"
        elif probe.get("stderr"):
            code, text = "probe_stderr", "程序向 stderr 写了内容"
        else:
            continue
        groups.setdefault((code, text), []).append(probe)
    return [{"code": code, "cases": [probe["name"] for probe in items], "message":
             f"额外探测输入 {_show(items[0]['input_file'])} 时{text}。如果这个输入符合题目要求，程序应正常结束并输出结果。"}
            for (code, text), items in groups.items()]


def analyze(result, cases):
    """result 为执行报告（compile、tests），cases 为公开用例定义。返回按重要程度排列的诊断。"""
    result = result or {}
    compile_report = result.get("compile") or {}
    tests = result.get("tests") or []
    failed_compile = bool(compile_report.get("exit_code")) and not tests
    insights = compile_insights(compile_report.get("stderr", ""), failed_compile)
    if failed_compile or not tests:
        return insights
    by_name = {case["name"]: case for case in cases}
    failing = [test for test in tests if not test.get("passed")]
    passing = [test for test in tests if test.get("passed")]
    groups = {}
    for test in failing:
        code, message = case_finding(test, by_name.get(test["name"]))
        groups.setdefault((code, message), []).append(test["name"])
    findings = [{"code": code, "message": message, "cases": names} for (code, message), names in groups.items()]
    outputs = {test.get("stdout", "") for test in tests}
    expected = {test["expected_stdout"] for test in tests}
    if len(tests) >= 3 and len(outputs) == 1 and "" not in outputs and len(expected) > 1 and failing:
        findings.insert(0, {"code": "constant_output", "message":
            f"无论输入是什么，输出都是 {_show(outputs.pop())}。程序可能没有真正读取文件内容，或结果是写死的。",
            "cases": [test["name"] for test in failing]})
    # 失败用例共有、通过用例都没有的输入特征，往往直接指向漏处理的情况。
    if failing and passing:
        features = lambda test: input_features(by_name[test["name"]]["input_file"]) if test["name"] in by_name else set()
        shared = set.intersection(*(features(test) for test in failing))
        for feature in sorted(shared):
            if not any(feature in features(test) for test in passing):
                findings.insert(0, {"code": "pattern", "message":
                    f"失败的用例都是「{feature}」的输入，通过的用例都不是。重点检查程序怎样处理这种输入。",
                    "cases": [test["name"] for test in failing]})
    findings += probe_insights(result.get("probes") or [])
    errors = [item for item in insights if item["code"] == "compile_error"]
    warnings = [item for item in insights if item["code"] != "compile_error"]
    return errors + findings + warnings
