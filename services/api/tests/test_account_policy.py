from copy import deepcopy
from httpx import ASGITransport,AsyncClient
from pydantic import ValidationError
import asyncio
import pytest

from labguide_api.auth import password_hash,password_matches
from labguide_api.main import app
from labguide_api.teacher import PackageUpload


def test_password_is_salted_and_wrong_password_is_rejected():
    first=password_hash('synthetic password')
    assert first!=password_hash('synthetic password')
    assert password_matches('synthetic password',first)
    assert not password_matches('wrong password',first)


def test_student_cannot_access_teacher_routes_and_strict_mode_requires_login(monkeypatch):
    async def scenario():
        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://127.0.0.1') as client:
            assert (await client.get('/teacher/packages')).status_code==403
            monkeypatch.setenv('LABGUIDE_AUTH_REQUIRED','1')
            assert (await client.get('/sessions')).status_code==401
    asyncio.run(scenario())


def test_teacher_only_material_cannot_be_silently_published():
    snapshot={'exercise_id':'synthetic','version':'1','title':'Probe','language':'c','entrypoint':'main.c',
        'statement':'Synthetic task','starter_code':'int main(void){return 0;}','public_test_suite':'probe-1',
        'materials':[{'id':'m','version':'1','content':'Student text'}],
        'public_tests':[{'name':'empty','input_file':'','expected_stdout':''}]}
    payload={'course_id':'synthetic','title':'Probe','public_snapshot':snapshot,
             'private_cases':[{'name':'secret','input_file':'secret','expected_stdout':'hidden'}],
             'reference_code':'int main(void){return 0;}'}
    assert 'private_cases' not in PackageUpload.model_validate(payload).public_snapshot.model_dump()
    unsafe=deepcopy(payload);unsafe['public_snapshot']['materials'][0]['visibility']='teacher'
    with pytest.raises(ValidationError): PackageUpload.model_validate(unsafe)


def test_reviewing_a_draft_cannot_approve_source_for_another_course(monkeypatch):
    from contextlib import contextmanager
    from uuid import uuid4
    from labguide_api import teacher
    statements=[]
    class Connection:
        def execute(self,statement): statements.append(str(statement))
    class Engine:
        @contextmanager
        def begin(self): yield Connection()
    monkeypatch.setattr(teacher,'app_engine',lambda:Engine())
    monkeypatch.setattr(teacher,'owned_package',lambda *args:{'public_snapshot':{
        'exercise_id':'another-teachers-exercise','version':'1','starter_code':'unreviewed payload'}})
    teacher.review(uuid4(),teacher.Reviewed(reviewed=True),{'id':uuid4()})
    assert statements and all('source_approvals' not in statement for statement in statements)
