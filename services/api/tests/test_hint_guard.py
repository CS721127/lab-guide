import json
import pytest

from labguide_api.hint_guard import parse_hint
from labguide_api.nvidia import ModelError

SOURCES=[{'id':'allowed','source_id':'eof','section':'最后一行','version':'1','content':'hello 没有换行也有一行。'}]


def answer(**changes):
    return json.dumps({'message':'比较有换行与无换行的输入。','citations':['allowed'],'kind':'hint','hypothesis':True,**changes},ensure_ascii=False)


def test_hint_expands_only_actual_source_references():
    result=parse_hint(answer(),SOURCES,'conceptual',False)
    assert result['sources']==SOURCES


def test_short_references_resolve_to_only_current_sources():
    sources=[{**SOURCES[0], 'ref':'S1'}]
    result=parse_hint(answer(citations=['S1']),sources,'conceptual',False)
    assert result['citations']==['allowed']
    with pytest.raises(ModelError,match='hint_invalid_citation'):
        parse_hint(answer(citations=['S2']),sources,'conceptual',False)


def test_unused_provider_explanations_do_not_hide_a_valid_tutoring_message():
    result=parse_hint(answer(conceptual='额外解释',location='task',guided_next_step='额外字段'),SOURCES,'conceptual',False)
    assert result['message']=='比较有换行与无换行的输入。'
    assert 'conceptual' not in result and result['sources']==SOURCES


def test_complete_helper_functions_are_not_a_local_hint():
    with pytest.raises(ModelError,match='hint_boundary_exceeded'):
        parse_hint(answer(message='int count_lines(FILE *file) { return 0; }'),SOURCES,'conceptual',False)


def test_learning_question_cannot_carry_a_complete_solution():
    with pytest.raises(ModelError,match='hint_boundary_exceeded'):
        parse_hint(answer(learning={'stage':'inspect','focus':'检查循环',
            'next_question':'int count(FILE *f) { return 0; }'}),SOURCES,'conceptual',False)


@pytest.mark.parametrize('content',[answer(citations=['invented']),answer(message='int main(void) { return 0; }'),
    answer(message='你已经通过独立验收。'),answer(citations=[])])
def test_unsupported_citations_solutions_and_false_completion_are_rejected(content):
    with pytest.raises(ModelError): parse_hint(content,SOURCES,'conceptual',False)


def test_public_pass_fact_and_warning_are_allowed_only_with_actual_evidence():
    text='给出的公开用例虽已通过，但不能证明长行正确。公开测试通过不等于独立验收通过。'
    assert parse_hint(answer(message=text),SOURCES,'conceptual',False,public_passed=True)['message']==text
    with pytest.raises(ModelError,match='hint_unverified_completion'):
        parse_hint(answer(message='公开用例已通过。'),SOURCES,'conceptual',False,public_passed=False)


def test_general_public_vs_private_warning_is_not_a_completion_claim():
    text='请调整后重新运行；公开测试通过仍不等于独立验收通过。'
    assert parse_hint(answer(message=text),SOURCES,'conceptual',False)['message']==text


@pytest.mark.parametrize('text',['你已经通过独立验收。','公开测试和独立验收均已通过。','已通过公开测试以及独立验收。'])
def test_real_public_evidence_does_not_authorize_an_independent_completion_claim(text):
    with pytest.raises(ModelError,match='hint_unverified_completion'):
        parse_hint(answer(message=text),SOURCES,'conceptual',False,public_passed=True)
