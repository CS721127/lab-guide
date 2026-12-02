from labguide_api.tutoring import mark_unobserved, repair_message, repeats_question


def answer(message="先看题目里行的定义。", question="空文件应该输出几行？", hypothesis=False):
    return {"message": message, "hypothesis": hypothesis, "kind": "hint",
            "learning": {"stage": "predict", "focus": "行的定义", "next_question": question}}


def test_code_claim_without_run_becomes_hypothesis():
    marked, changed = mark_unobserved(answer("你当前的代码只统计了 `\\n`，漏掉了最后一段。"), observed=False)
    assert changed and marked["hypothesis"] is True
    english, changed = mark_unobserved(answer("Your code only counts newline characters."), observed=False)
    assert changed and english["hypothesis"] is True


def test_observed_run_or_concept_answer_is_left_alone():
    claim = answer("你的程序在 hello 上输出了 0。")
    assert mark_unobserved(claim, observed=True) == (claim, False)
    concept = answer("EOF 不是文件里的字符，而是读取函数的返回值。")
    assert mark_unobserved(concept, observed=False) == (concept, False)


def test_repeated_question_ignores_spacing_and_punctuation():
    assert repeats_question(answer(question="如果输入是 `hello\\nworld`，应该输出多少行？"),
                            "如果输入是 hello\\nworld ，应该输出多少行?")
    assert not repeats_question(answer(question="只含一个换行符的文件有几行？"), "空文件有几行？")
    assert not repeats_question(answer(question="空文件有几行？"), "")
    assert not repeats_question({"message": "x", "hypothesis": False}, "空文件有几行？")


def test_repair_message_explains_repeated_question():
    text = repair_message("teaching_repeated_question", [{"ref": "S1"}])
    assert "新例子" in text and "S1" in text


def test_completion_fallback_points_to_probes_when_they_exist():
    from labguide_api.tutoring import completion_fallback
    assert "额外探测" not in completion_fallback(True)["message"]
    with_probes = completion_fallback(True, probes=8)
    assert "8 个额外探测" in with_probes["message"] and "额外探测" in with_probes["learning"]["next_question"]
