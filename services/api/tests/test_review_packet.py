from copy import deepcopy
from labguide_api.review_packet import render_packet


def test_packet_exposes_missing_evidence_and_keeps_scores_blank():
    report={'provider':'test','model':'model','records':[{'case_id':'case-1','status':'failed','error_code':'model_timeout',
        'review':{'diagnosis':None}}]}
    original=deepcopy(report)
    result=render_packet(report)
    assert '未记录实际输入' in result and 'model_timeout' in result
    assert '待评' in result and report==original


def test_code_fences_cannot_break_the_review_document():
    report={'provider':'test','model':'model','records':[{'case_id':'one','status':'completed',
        'context':{'task':'task','code':'/* ``` */','sources':[],'public_execution':{'outcome':'test_failed'}},
        'response':{'content':'{"message":"hint", "citations":[]}'}}]}
    result=render_packet(report)
    assert '````c\n/* ``` */\n````' in result
    assert 'test_failed' in result and 'hint' in result


def test_export_refuses_to_overwrite_handwritten_comments(tmp_path):
    import os,subprocess,sys,json
    from labguide_api.database import ROOT
    path=tmp_path/'report.json';path.write_text(json.dumps({'records':[]}))
    original=path.read_bytes();output=tmp_path/'review.md'
    command=[sys.executable,str(ROOT/'deploy/export_hint_review.py'),'--report',str(path),'--output',str(output)]
    env={**os.environ,'PYTHONPATH':str(ROOT/'services/api/src')}
    assert subprocess.run(command,env=env,capture_output=True).returncode==0
    assert subprocess.run(command,env=env,capture_output=True).returncode==0
    output.write_text('我的评语：请保留')
    assert subprocess.run(command,env=env,capture_output=True).returncode!=0
    assert output.read_text()=='我的评语：请保留' and path.read_bytes()==original
