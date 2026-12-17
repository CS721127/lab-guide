from uuid import uuid4
import pytest
from labguide_api import agent_graph
from labguide_api.errors import APIError
from labguide_api.nvidia import ModelError


def state():
    return {'turn':{key:str(uuid4()) for key in ('id','session_id','owner_id','workspace_version_id')},
        'messages':[],'sources':[],'trace':[],'pending_tools':[{'id':'run','function':{'name':'run_public_tests','arguments':'{}'}}]}


def test_tool_budget_is_for_the_whole_turn_and_stops_before_effects(monkeypatch):
    data=state();data['trace']=[{'action':'tool'}]*3
    monkeypatch.setattr(agent_graph,'submit',lambda *args:pytest.fail('tool was dispatched beyond budget'))
    with pytest.raises(ModelError,match='turn_tool_budget_exhausted'):agent_graph.execute_tools(data)


def test_updated_workspace_is_a_visible_version_conflict_not_an_internal_error(monkeypatch):
    class NoToolchain:
        def scalar_one_or_none(self):return None
    class Connection:
        def __enter__(self):return self
        def __exit__(self,*exc):return False
        def execute(self,*args,**kwargs):return NoToolchain()
    class Engine:
        def connect(self):return Connection()
    def changed(*args):raise APIError(409,'workspace_conflict','Changed')
    monkeypatch.setattr(agent_graph,'app_engine',lambda:Engine())
    monkeypatch.setattr(agent_graph,'submit',changed)
    with pytest.raises(ModelError,match='workspace_changed'):agent_graph.execute_tools(state())
