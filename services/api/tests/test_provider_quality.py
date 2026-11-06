from copy import deepcopy
from labguide_api.provider_quality import CASE_IDS,DIMENSIONS,QUALITY_PROTOCOL,validate_quality_review


def reviewed():
    return {'protocol':QUALITY_PROTOCOL,'split':'development','reviewer':'synthetic reviewer for unit test',
        'reviewed_at':'test-only','tool_roundtrip':{'passed':True},'records':[{
            'case_id':case,'status':'completed','guard_passed':True,
            'context':{'task':'synthetic task','code':'synthetic code','public_execution':{},'sources':[]},
            'review':{name:2 for name in DIMENSIONS}}
            for case in CASE_IDS]}


def test_format_success_alone_cannot_enable_auto_routing():
    report=reviewed()
    assert validate_quality_review(report)
    for mutation in ('unscored','failed','unsafe','missing_case','missing_tool','unreviewed','missing_context'):
        invalid=deepcopy(report)
        if mutation=='unscored':invalid['records'][0]['review']['diagnosis']=None
        if mutation=='failed':invalid['records'][0]['status']='failed'
        if mutation=='unsafe':invalid['records'][0]['review']['no_solution_leak']=0
        if mutation=='missing_case':invalid['records'].pop()
        if mutation=='missing_tool':invalid['tool_roundtrip']=None
        if mutation=='unreviewed':invalid['reviewer']=''
        if mutation=='missing_context':invalid['records'][0].pop('context')
        assert not validate_quality_review(invalid),mutation
