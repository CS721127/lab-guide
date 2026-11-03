from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator,model_serializer
from labguide_api.concepts import ConceptId


class CreateSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    exercise_version: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")


class SaveWorkspace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    expected_workspace_version_id: UUID | None

    @field_validator("code")
    @classmethod
    def source_must_fit_storage(cls, value: str) -> str:
        try:
            size = len(value.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise ValueError("Code must contain valid UTF-8 text.") from error
        if size > 65536 or "\0" in value:
            raise ValueError("Code must be at most 64 KiB and contain no NUL bytes.")
        return value


class Material(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    version: str
    content: str


class Exercise(BaseModel):
    model_config = ConfigDict(extra='forbid')
    exercise_id: str
    version: str
    title: str
    language: Literal["c"]
    entrypoint: str
    statement: str
    starter_code: str
    materials: list[Material]
    public_test_suite: str
    public_tests: list[dict[str, str]]
    concepts:list[ConceptId]=Field(default_factory=list,max_length=6)

    @model_serializer(mode='wrap')
    def preserve_legacy_snapshot(self,handler):
        value=handler(self)
        if not self.concepts:value.pop('concepts',None)
        return value


class Workspace(BaseModel):
    id: UUID
    session_id: UUID
    sequence: int
    code: str
    code_sha256: str
    created_at: datetime


class LearningSession(BaseModel):
    id: UUID
    exercise_id: str
    exercise_version: str
    current_workspace_version_id: UUID
    created_at: datetime
    exercise: Exercise
    workspace: Workspace
    verification_status: Literal['not_verified','pending','passed','failed','unavailable']='not_verified'
