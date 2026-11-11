"""项目自述必须可恢复、隔离且不能被迟到请求覆盖。"""
from uuid import uuid4

from test_learning import learner, course, start, request


def test_hint_freezes_declared_project_and_rejects_stale_context(learner, monkeypatch):
    monkeypatch.setenv('NVIDIA_API_KEY', 'test-only')
    session = start()
    path = f"/sessions/{session['id']}/project-context"
    old = request('PUT', path, json={'goal': '理解最后一行边界', 'blocker': '还没理解 EOF'}).json()
    hint_body = {'workspace_version_id': session['workspace']['id'], 'message': '解释下一步',
                 'expected_project_context_id': old['id']}
    key = uuid4()
    queued = request('POST', f"/sessions/{session['id']}/agent-turns", key=key, json=hint_body)
    assert queued.status_code == 202, queued.text
    newer = request('PUT', path, json={'expected_context_id': old['id'], 'goal': '改用其他解法'}).json()
    assert queued.json()['project_context'] == old
    assert request('GET', f"/agent-turns/{queued.json()['id']}").json()['project_context'] == old
    assert request('POST', f"/sessions/{session['id']}/agent-turns", key=key, json=hint_body).json() == queued.json()
    # 撤销排队任务仅发生在隔离的合成测试库，用来检查另一个新请求的版本条件。
    from sqlalchemy import update
    from labguide_api.agent_api import turns
    from uuid import UUID
    with learner[1].begin() as connection:
        connection.execute(update(turns).where(turns.c.id == UUID(queued.json()['id'])).values(status='failed'))
    conflict = request('POST', f"/sessions/{session['id']}/agent-turns", json=hint_body)
    assert conflict.status_code == 409
    assert conflict.json()['error']['code'] == 'project_context_conflict'
    assert request('GET', path).json()['declaration'] == newer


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


def test_agent_uses_queued_context_and_code_not_later_edits(learner, monkeypatch):
    import json
    from uuid import UUID
    from sqlalchemy import delete
    from labguide_api import agent_graph
    from labguide_api.agent_worker import process_agent_one
    from labguide_api.model_budget import requests
    from labguide_api.nvidia import NvidiaClient, QUICK_MODEL
    from labguide_api.database import checkpoint_url
    from langgraph.checkpoint.postgres import PostgresSaver
    monkeypatch.setenv('NVIDIA_API_KEY', 'test-only')
    monkeypatch.setenv('LABGUIDE_QUICK_HINTS', '1')
    queries = []
    def unexpected_embedding(*args):
        raise AssertionError('Quick hints use local retrieval only.')
    monkeypatch.setattr(agent_graph, 'prepare_retrieval', unexpected_embedding)
    retrieve = agent_graph.retrieve
    def local_retrieve(connection, exercise, version, query, *, owner):
        assert owner is None
        queries.append(query)
        return retrieve(connection, exercise, version, query)
    monkeypatch.setattr(agent_graph, 'retrieve', local_retrieve)
    captured = []
    def complete(self, messages, **kwargs):
        assert self.model == QUICK_MODEL
        assert {tool['function']['name'] for tool in kwargs['tools']} == {'run_public_tests', 'retrieve_materials'}
        captured.append(json.loads(messages[1]['content']))
        return {'content': json.dumps({'message': '先确认末尾字符与 EOF 的区别，再检查循环退出条件。',
            'citations': [], 'kind': 'clarification', 'hypothesis': True}),
            'tool_calls': [], 'model': 'test', 'usage': {}, 'duration_ms': 1}
    monkeypatch.setattr(NvidiaClient, 'complete', complete)
    session = start()
    path = f"/sessions/{session['id']}/project-context"
    declaration = request('PUT', path, json={'goal': '理解字符读取', 'current_work': '追踪字符', 'blocker': '项目卡点标记'}).json()
    from labguide_api.run_store import claim_run, finalize_run
    run = request('POST', f"/sessions/{session['id']}/runs", json={
        'workspace_version_id': session['workspace']['id']}).json()
    assert finalize_run(claim_run(), 'test_failed', {'tests': []})
    turn = request('POST', f"/sessions/{session['id']}/agent-turns", json={
        'workspace_version_id': session['workspace']['id'], 'message': '下一步怎么检查',
        'expected_project_context_id': declaration['id']}).json()
    request('PUT', path, json={'expected_context_id': declaration['id'], 'goal': '后来改掉的目标'})
    request('PUT', f"/sessions/{session['id']}/workspace", json={
        'expected_workspace_version_id': session['workspace']['id'], 'code': '// later edit'})
    try:
        assert process_agent_one()
        final = request('GET', f"/agent-turns/{turn['id']}").json()
        assert final['status'] == 'finished', final
        assert len(captured) == 1
        context = captured[0]
        assert context['project_context']['declaration'] == declaration
        assert context['project_context']['workspace']['id'] == session['workspace']['id']
        assert context['code'] == session['workspace']['code']
        assert context['public_execution']['run_id'] == run['id']
        assert '项目卡点标记' in queries[0]
        assert '后来改掉的目标' not in json.dumps(context, ensure_ascii=False)
        assert context['independent_verification_passed'] is False
        assert 'reference.c' not in json.dumps(context)
        assert final['trace'][0]['basis'] == context['project_context']
        assert final['is_current'] is False
    finally:
        with PostgresSaver.from_conn_string(checkpoint_url()) as saver:
            saver.delete_thread(turn['id'])
        with learner[1].begin() as connection:
            connection.execute(delete(requests).where(requests.c.owner_id == learner[0]))
