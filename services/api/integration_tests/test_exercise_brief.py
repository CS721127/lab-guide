"""题目要点的查看与教师确认。"""
from uuid import uuid4

from sqlalchemy import delete, insert

from test_learning import learner, course, request
from labguide_api.auth import teacher_principal
from labguide_api.exercise_brief import briefs
from labguide_api.main import app

BRIEF = {"requirements": [{"id": "R1", "text": "空文件输出 lines=0"}, {"id": "R2", "text": "末尾无换行也算一行"}],
         "tests": [], "uncovered": [], "pitfalls": []}


def test_brief_can_be_read_and_only_teachers_confirm_it(learner):
    owner, admin = learner
    with admin.begin() as connection:
        connection.execute(delete(briefs).where(briefs.c.exercise_id == "c-file-001"))
    assert request("GET", "/exercises/c-file-001/1.0.0/brief").status_code == 404
    with admin.begin() as connection:
        connection.execute(insert(briefs).values(exercise_id="c-file-001", version="1.0.0", brief=BRIEF, model="synthetic"))
    try:
        found = request("GET", "/exercises/c-file-001/1.0.0/brief").json()
        assert found["requirements"][1]["id"] == "R2" and "未经教师确认" in found["source"]
        denied = request("POST", "/teacher/exercise-briefs/c-file-001/1.0.0/review")
        assert denied.status_code in (401, 403)
        app.dependency_overrides[teacher_principal] = lambda: {"id": uuid4(), "username": "teacher", "role": "teacher"}
        confirmed = request("POST", "/teacher/exercise-briefs/c-file-001/1.0.0/review")
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["source"] == "教师已确认"
        assert request("POST", "/teacher/exercise-briefs/c-file-001/9.9.9/review").status_code == 404
    finally:
        app.dependency_overrides.pop(teacher_principal, None)
        with admin.begin() as connection:
            connection.execute(delete(briefs).where(briefs.c.exercise_id == "c-file-001"))
