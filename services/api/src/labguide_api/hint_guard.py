"""模型文字不是验收依据；引用必须来自本回合实际资料。"""
import json
import re
from typing import Literal

from pydantic import BaseModel,ConfigDict,Field,ValidationError
from labguide_api.nvidia import ModelError


class HintAnswer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    message:str=Field(min_length=1,max_length=1200)
    citations:list[str]=Field(max_length=4)
    kind:Literal['hint','clarification']
    hypothesis:bool


def parse_hint(content,sources,level,verified,*,require_citations=True):
    try:
        answer=HintAnswer.model_validate_json(content)
    except ValidationError:
        raise ModelError('hint_invalid_format') from None
    allowed={item['id']:item for item in sources}
    if any(item not in allowed for item in answer.citations):
        raise ModelError('hint_invalid_citation')
    if require_citations and answer.kind=='hint' and not answer.citations:
        raise ModelError('hint_missing_citation')
    if re.search(r'int\s+main\s*\(|#include|```|<think>',answer.message):
        raise ModelError('hint_boundary_exceeded')
    if len(answer.message) > (500 if level=='conceptual' else 900 if level=='location' else 1200):
        raise ModelError('hint_boundary_exceeded')
    if not verified and re.search(r'已.{0,5}(通过|完成|达标)|验收.{0,3}通过|all tests pass|completed successfully',answer.message,re.I):
        raise ModelError('hint_unverified_completion')
    return {**answer.model_dump(),'sources':[allowed[item] for item in answer.citations]}
