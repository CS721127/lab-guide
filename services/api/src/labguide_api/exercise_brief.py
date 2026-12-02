"""题目要点：模型对题目的整理，按题目版本缓存在本地数据库，可供教师查看和确认。

只根据学生可见的题目说明、公开用例与公开资料生成，不读取参考实现或隐藏用例。
未经教师确认的要点在辅导上下文中标明来源，辅导模型仍以 task 原文为准。
"""
import json
import os
from uuid import uuid4

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Column, DateTime, String, Table, func, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from labguide_api.auth import teacher_principal
from labguide_api.database import app_engine
from labguide_api.errors import APIError
from labguide_api.learner_context import annotate_tests
from labguide_api.learning import Owner
from labguide_api.tables import courses, exercise_versions
from labguide_api.llm_gateway import generate as call_model
from labguide_api.nvidia import ModelError
from labguide_api.tables import metadata
from typing import Annotated
from fastapi import Depends

router = APIRouter(tags=["exercise-brief"])
Teacher = Annotated[dict, Depends(teacher_principal)]

briefs = Table("exercise_briefs", metadata,
    Column("exercise_id", String(64), primary_key=True), Column("version", String(32), primary_key=True),
    Column("brief", JSONB), Column("model", String(128)), Column("reviewed_by", String(64)),
    Column("reviewed_at", DateTime(timezone=True)), Column("created_at", DateTime(timezone=True)))

PROMPT = """你是 C 编程课程的出题老师。只根据给出的题目说明、公开用例和资料，整理一份供辅导老师使用的题目要点。
只输出一个 JSON 对象，不要代码围栏：
{"requirements":[{"id":"R1","text":"一条可检验的要求"}],
 "tests":[{"name":"公开用例名","checks":["R1"],"why":"它检验了什么"}],
 "uncovered":[{"requirement":"R2","probe_input":"一个能检验该要求的输入（用 ↵ 表示换行）","what_to_check":"观察什么"}],
 "pitfalls":["这道题常见的一个错误理解或写法"]}
要求拆成 3 到 8 条，每条只说一件事，覆盖输入、输出格式、边界情况和错误处理。
uncovered 只列公开用例没有覆盖的要求，最多 5 条；不要写出期望输出，也不要写任何代码。pitfalls 最多 5 条。"""


class Requirement(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(pattern=r"^R\d{1,2}$")
    text: str = Field(min_length=2, max_length=200)


class TestCoverage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    checks: list[str] = Field(max_length=8)
    why: str = Field(max_length=200)


class Probe(BaseModel):
    model_config = ConfigDict(extra="ignore")
    requirement: str
    probe_input: str = Field(max_length=200)
    what_to_check: str = Field(max_length=200)


class Brief(BaseModel):
    model_config = ConfigDict(extra="ignore")
    requirements: list[Requirement] = Field(min_length=2, max_length=8)
    tests: list[TestCoverage] = Field(max_length=10)
    uncovered: list[Probe] = Field(default_factory=list, max_length=5)
    pitfalls: list[str] = Field(default_factory=list, max_length=5)


def parse(content, public_tests):
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[-1]
    try:
        brief = Brief.model_validate(json.loads(text))
    except (ValueError, ValidationError):
        raise ModelError("brief_invalid_format") from None
    ids = {item.id for item in brief.requirements}
    names = {test["name"] for test in public_tests}
    # 只保留指向真实用例和真实要求的条目，防止模型凭空引用。
    brief.tests = [test for test in brief.tests if test.name in names and set(test.checks) <= ids]
    brief.uncovered = [probe for probe in brief.uncovered if probe.requirement in ids
                       and "#include" not in probe.probe_input and "{" not in probe.probe_input]
    return brief.model_dump()


def stored(connection, exercise_id, version):
    row = connection.execute(select(briefs).where(briefs.c.exercise_id == exercise_id,
        briefs.c.version == version)).mappings().one_or_none()
    if row is None:
        return None
    return {**row["brief"], "source": "教师已确认" if row["reviewed_at"] else "模型整理，未经教师确认，以 task 原文为准"}


def ensure(engine, owner, snapshot, allowed_providers):
    """读取缓存；没有时请求一次模型生成并保存。失败时返回 None，不影响本轮辅导。"""
    with engine.connect() as connection:
        existing = stored(connection, snapshot["exercise_id"], snapshot["version"])
    if existing is not None or os.environ.get("LABGUIDE_EXERCISE_BRIEFS", "1") == "0":
        return existing
    payload = {"task": snapshot["statement"], "public_tests": annotate_tests(snapshot["public_tests"]),
               "materials": [item["content"][:1500] for item in snapshot.get("materials", [])[:3]]}
    try:
        result = call_model(owner, [{"role": "system", "content": PROMPT},
                                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                            tools=None, quick=True, request_id=uuid4(), max_tokens=1200,
                            allowed_providers=allowed_providers)
        brief = parse(result["content"], snapshot["public_tests"])
    except ModelError:
        return None
    with engine.begin() as connection:
        connection.execute(insert(briefs).values(exercise_id=snapshot["exercise_id"], version=snapshot["version"],
            brief=brief, model=result.get("model"), created_at=func.now()).on_conflict_do_nothing())
        return stored(connection, snapshot["exercise_id"], snapshot["version"])


@router.get("/exercises/{exercise_id}/{version}/brief")
def read_brief(exercise_id: str, version: str, response: Response, owner: Owner):
    """题目要点只由公开内容整理而来，学生与教师都可以查看 AI 对题目的理解。"""
    response.headers["Cache-Control"] = "no-store"
    with app_engine().connect() as connection:
        found = stored(connection, exercise_id, version)
    if found is None:
        raise APIError(404, "brief_not_found", "No brief has been prepared for this exercise version.")
    return found


@router.post("/teacher/exercise-briefs/{exercise_id}/{version}/review")
def review_brief(exercise_id: str, version: str, teacher: Teacher):
    """课程所属教师确认要点后，辅导上下文中的来源改为“教师已确认”。"""
    with app_engine().begin() as connection:
        course = connection.execute(select(courses.c.owner_id).join(exercise_versions,
            exercise_versions.c.course_id == courses.c.id).where(exercise_versions.c.exercise_id == exercise_id,
            exercise_versions.c.version == version)).mappings().one_or_none()
        if course is None:
            raise APIError(404, "exercise_not_found", "Exercise version was not found.")
        if course["owner_id"] is not None and course["owner_id"] != teacher["id"]:
            raise APIError(403, "course_forbidden", "This course is not yours.")
        changed = connection.execute(update(briefs).where(briefs.c.exercise_id == exercise_id,
            briefs.c.version == version).values(reviewed_by=teacher["username"], reviewed_at=func.now())).rowcount
        if not changed:
            raise APIError(404, "brief_not_found", "No brief has been prepared for this exercise version.")
        return stored(connection, exercise_id, version)
