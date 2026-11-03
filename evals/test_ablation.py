from run_ablation import PROFILES,blind_context,dataset
from summarize import summarize


def test_blind_input_does_not_include_private_labels_or_grader_data():
    cases,_=dataset();case=cases[0]
    base=blind_context(case,'B0')
    assert set(base)=={'task','code','student_request'}
    assert not {'private_tests','expected_state','failure_tag','reference_code'}.intersection(base)
    assert 'sources' in blind_context(case,'B1')
    assert 'public_execution' in blind_context(case,'B2',{'outcome':'test_failed'})
    full=blind_context(case,'B3',{},False)
    assert full['independent_verification_passed'] is False


def test_summary_keeps_failures_in_denominator_and_unknown_quality_unknown():
    result=summarize({'records':[{'profile':'B0','family':'f','status':'failed','duration_ms':10},
        {'profile':'B0','family':'f','status':'completed','duration_ms':20,'json_valid':True}]})['B0']
    assert result['attempted']==2 and result['completed']==1
    assert result['diagnosis_accuracy'] is None and result['manually_reviewed']==0
