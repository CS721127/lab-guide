"""模型文字不是验收依据；引用必须来自本回合实际资料。"""
import json
import re
from typing import Literal

from pydantic import BaseModel,ConfigDict,Field,ValidationError
from labguide_api.nvidia import ModelError


class TeachingStep(BaseModel):
    model_config=ConfigDict(extra='forbid')
    stage:Literal['understand','predict','inspect','test','reflect']
    focus:str=Field(min_length=1,max_length=200)
    next_question:str=Field(min_length=1,max_length=500)


class HintAnswer(BaseModel):
    # 只使用这些已验证字段，供应商附加的说明字段不会进入展示或工具执行。
    model_config=ConfigDict(extra='ignore')
    message:str=Field(min_length=1,max_length=1200)
    citations:list[str]=Field(max_length=4)
    kind:Literal['hint','clarification']
    hypothesis:bool
    learning:TeachingStep|None=None


def unsupported_completion(message,public_passed):
    # 只移除明确的否定/区别说明，剩余肯定结论仍需独立验收。
    checked=re.sub(r'(?:不等于|不代表|不意味着|不表示|不能证明|不能说明)(?:已经|已)?(?:独立验收(?:已经|已)?通过|通过独立验收|完成(?:本题|练习|任务))','仍需验证',message)
    checked=re.sub(r'(?:独立)?验收(?:尚未|还未|仍未|并未|没有|未能|未)通过','尚未验收',checked)
    clauses=re.split(r'[，,。！？!?；;\n]|但是?|不过|然而',checked)
    for clause in clauses:
        if public_passed and not re.search(r'验收|隐藏|私有',clause):
            clause=re.sub(r'公开(?:测试|用例)(?:(?:已经|已|虽|均|都|全部))*通过','公开事实',clause)
            clause=re.sub(r'已(?:经)?通过(?:了)?(?:全部|所有)?公开(?:测试|用例)','公开事实',clause)
        if re.search(r'已.{0,5}(通过|完成|达标)|验收.{0,16}通过|all tests pass|completed successfully',clause,re.I):
            return True
    return False


def parse_hint(content,sources,level,verified,*,require_citations=True,public_passed=False):
    try:
        answer=HintAnswer.model_validate_json(content)
    except ValidationError:
        raise ModelError('hint_invalid_format') from None
    allowed={item['id']:item for item in sources}
    references={item.get('ref',item['id']):item['id'] for item in sources}
    citations=[references.get(item,item) for item in answer.citations]
    if any(item not in allowed for item in citations):
        raise ModelError('hint_invalid_citation')
    if require_citations and answer.kind=='hint' and not answer.citations:
        raise ModelError('hint_missing_citation')
    student_text=answer.message+'\n'+(answer.learning.next_question if answer.learning else '')
    if re.search(r'int\s+main\s*\(|#include|```|<think>',student_text):
        raise ModelError('hint_boundary_exceeded')
    if re.search(r'\b(?:void|int|long|char|float|double|size_t|bool)\s+\**\s*\w+\s*\([^)]*\)\s*\{',student_text):
        raise ModelError('hint_boundary_exceeded')
    if len(answer.message) > (500 if level=='conceptual' else 900 if level=='location' else 1200):
        raise ModelError('hint_boundary_exceeded')
    if not verified and unsupported_completion(student_text,public_passed):
        raise ModelError('hint_unverified_completion')
    return {**answer.model_dump(exclude_none=True),'citations':citations,
            'sources':[allowed[item] for item in dict.fromkeys(citations)]}
