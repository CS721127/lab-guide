from labguide_api.retrieval import chunks_from_snapshot, search_chunks


def test_chinese_and_code_identifiers_find_real_sections_without_private_material():
    snapshot={"exercise_id":"one", "version":"1", "materials":[
        {"id":"eof", "version":"1", "content":"# EOF 与边界\n\nEOF 不是字符。\n\n## 最后一行\n\nhello 没有换行符也有一行。"}]}
    chunks=chunks_from_snapshot(snapshot)
    hits=search_chunks(chunks,"最后一行没有换行符",3)
    assert hits[0]['section'] == '最后一行'
    assert hits[0]['source_id'] == 'eof' and hits[0]['version'] == '1'
    assert all(item['exercise_id']=='one' for item in hits)
    assert search_chunks(chunks,'zxqv_no_evidence',3) == []


def test_code_examples_are_not_split_at_heading_like_lines():
    snapshot={"exercise_id":"one", "version":"1", "materials":[
        {"id":"code", "version":"1", "content":"# 示例\n\n```c\n## inside code\n```\n\n解释"}]}
    chunks=chunks_from_snapshot(snapshot)
    assert len(chunks)==1 and '## inside code' in chunks[0]['content']
