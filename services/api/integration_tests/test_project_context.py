"""项目自述必须可恢复、隔离且不能被迟到请求覆盖。"""
from uuid import uuid4

from test_learning import learner, course, start, request


def test_context_is_optional_persistent_and_replay_does_not_rewind(learner):
    session = start()
    path = f"/sessions/{session['id']}/project-context"
    initial = request('GET', path)
    assert initial.status_code == 200, initial.text
    assert initial.json()['declaration'] is None
    assert initial.json()['workspace']['id'] == session['workspace']['id']
    body = {'expected_context_id': None, 'goal': '理解没有换行的最后一行',
            'current_work': '检查逐字符读取循环', 'blocker': 'EOF 与最后一个字符如何区分'}
    key = uuid4()
    saved = request('PUT', path, key=key, json=body)
    assert saved.status_code == 201, saved.text
    declaration = saved.json()
    assert declaration['goal'] == body['goal']
    newer = request('PUT', path, json={**body, 'expected_context_id': declaration['id'], 'blocker': '已找到问题，正在补边界用例'})
    assert newer.status_code == 201, newer.text
    assert request('PUT', path, key=key, json=body).json() == declaration
    assert request('GET', path).json()['declaration'] == newer.json()
    conflict = request('PUT', path, json=body)
    assert conflict.status_code == 409
    assert conflict.json()['error']['code'] == 'project_context_conflict'
    assert request('GET', path).headers['cache-control'] == 'no-store'


def test_context_owned_checks_apply_before_reads_writes_and_replay(learner):
    owner, admin = learner
    session = start()
    path = f"/sessions/{session['id']}/project-context"
    key = uuid4()
    body = {'expected_context_id': None, 'goal': '我的说明'}
    assert request('PUT', path, key=key, json=body).status_code == 201
    from labguide_api.main import app
    from labguide_api.learning import local_owner
    app.dependency_overrides[local_owner] = lambda: uuid4()
    for method in ('GET', 'PUT'):
        response = request(method, path, key=key, **({'json': body} if method == 'PUT' else {}))
        assert response.status_code == 404
        assert '我的说明' not in response.text
