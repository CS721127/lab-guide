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
def test_long_chapter_is_split_with_bounded_complete_source_coverage():
    from labguide_api.retrieval import chunks_from_snapshot
    body='x'*18000
    snapshot={'exercise_id':'long','version':'1','materials':[{'id':'m','version':'1','content':'# Long\n'+body}]}
    chunks=chunks_from_snapshot(snapshot)
    assert len(chunks)>1 and all(len(chunk['section']+'\n'+chunk['content'])<=8000 for chunk in chunks)
    assert chunks[0]['char_start']==0 and chunks[-1]['char_end']==len(body)
    for previous,current in zip(chunks,chunks[1:]):assert current['char_start']<previous['char_end']
    for chunk in chunks:assert chunk['content']==body[chunk['char_start']:chunk['char_end']]


def test_splitting_one_chapter_does_not_reassign_another_chapters_identity():
    from labguide_api.retrieval import chunks_from_snapshot
    def snapshot(size):
        return {'exercise_id':'identity','version':'1','materials':[{'id':'m','version':'1',
            'content':'# First\n'+'x'*size+'\n# Second\nsecond evidence\n# Third\nthird evidence'}]}
    before=chunks_from_snapshot(snapshot(5000));after=chunks_from_snapshot(snapshot(7000))
    previous={chunk['content']:chunk['id'] for chunk in before}
    for chunk in after:
        if chunk['content'] in ('second evidence','third evidence'):
            assert chunk['id']==previous[chunk['content']]
            assert not chunk['id'].endswith((':1',':2'))
