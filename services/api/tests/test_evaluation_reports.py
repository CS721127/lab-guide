import json

def test_dashboard_keeps_failures_and_never_returns_raw_model_text(tmp_path,monkeypatch):
    from labguide_api import evaluation_reports
    path=tmp_path/'fixed-report.json'
    path.write_text(json.dumps({'settings':{'model':'test-model'},'records':[
        {'profile':'B0','family':'family-a','status':'completed','duration_ms':10,'response':{'content':'PRIVATE_RAW_OUTPUT_SENTINEL'}},
        {'profile':'B0','family':'family-a','status':'failed','duration_ms':30,'error_code':'model_timeout'}]}))
    monkeypatch.setattr(evaluation_reports,'REPORT_FILES',{'fixed':path})
    result=evaluation_reports.report_summaries()
    assert result['items'][0]['profiles']['B0']['attempted']==2
    assert result['items'][0]['profiles']['B0']['completed']==1
    assert result['items'][0]['profiles']['B0']['diagnosis_accuracy'] is None
    assert 'PRIVATE_RAW_OUTPUT_SENTINEL' not in json.dumps(result)


def test_missing_or_currently_writing_report_is_visible_as_unavailable(tmp_path,monkeypatch):
    from labguide_api import evaluation_reports
    path=tmp_path/'writing.json';path.write_text('{')
    monkeypatch.setattr(evaluation_reports,'REPORT_FILES',{'writing':path,'missing':tmp_path/'missing.json'})
    assert all(item['status']=='unavailable' for item in evaluation_reports.report_summaries()['items'])
