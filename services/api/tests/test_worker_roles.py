import importlib.util
from labguide_api.database import ROOT


def load_worker():
    spec=importlib.util.spec_from_file_location('labguide_worker_role_test',ROOT/'services/runner/worker.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_execution_role_never_runs_model_or_course_jobs(monkeypatch):
    worker=load_worker();called=[]
    monkeypatch.setattr(worker,'process_one',lambda:called.append('execution') or True)
    monkeypatch.setattr(worker,'process_agent_one',lambda:called.append('agent') or True)
    monkeypatch.setattr(worker,'process_package_one',lambda:called.append('course') or True)
    assert worker.process_role_once('execution')
    assert called==['execution']


def test_agent_role_never_waits_for_compilation_or_package_regression(monkeypatch):
    worker=load_worker();called=[]
    monkeypatch.setattr(worker,'process_one',lambda:called.append('execution') or True)
    monkeypatch.setattr(worker,'process_agent_one',lambda:called.append('agent') or True)
    monkeypatch.setattr(worker,'process_package_one',lambda:called.append('course') or True)
    assert worker.process_role_once('agent')
    assert called==['agent']
