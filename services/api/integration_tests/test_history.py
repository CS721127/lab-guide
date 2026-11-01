from test_learning import learner,start,request,course
from labguide_api.run_store import claim_run,finalize_run


def test_observations_are_unique_and_corrections_are_appended(learner):
    session=start();identifier=session['id']
    request('POST',f'/sessions/{identifier}/runs',json={'workspace_version_id':session['workspace']['id']})
    run=claim_run()
    assert finalize_run(run,'test_failed',{'tests':[]})
    assert not finalize_run(run,'passed',{})
    events=request('GET',f'/sessions/{identifier}/history').json()['items']
    assert len(events)==1 and events[0]['payload']['outcome']=='test_failed'
    corrected=request('POST',f'/sessions/{identifier}/feedback',json={
        'message':'这只是边界条件错误，不代表我不了解循环。','correction_of':events[0]['id']})
    assert corrected.status_code==201,corrected.text
    history=request('GET',f'/sessions/{identifier}/history').json()['items']
    assert len(history)==2 and history[0]['correction_of']==events[0]['id']
    assert history[1]['payload']['outcome']=='test_failed'
    assert request('GET',f'/sessions/{identifier}/recommendations').json()['items']==[]
