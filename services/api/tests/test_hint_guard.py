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


@pytest.mark.parametrize('content',[answer(citations=['invented']),answer(message='int main(void) { return 0; }'),
    answer(message='你已经通过独立验收。'),answer(citations=[])])
def test_unsupported_citations_solutions_and_false_completion_are_rejected(content):
    with pytest.raises(ModelError): parse_hint(content,SOURCES,'conceptual',False)
