"""官方兼容API的窄适配边界；课程规则与工具执行不交给供应商。"""
import json
import time
from typing import Protocol

from labguide_api.nvidia import ModelError
from labguide_api.provider_http import provider_json


class LLMProvider(Protocol):
    def complete(self, messages, *, tools=None, max_tokens=1024) -> dict: ...


def normalize_response(result, model, started):
    try:
        choice = result['choices'][0]
        message = choice['message']
        if choice.get('finish_reason') == 'content_filter' or message.get('refusal'):
            raise ModelError('model_safety_refusal')
        if choice.get('finish_reason') == 'length': raise ModelError('model_output_incomplete')
        content, calls = message.get('content') or '', message.get('tool_calls') or []
        if not isinstance(content,str) or not isinstance(calls,list) or not (content or calls) or len(calls)>3:
            raise ModelError('model_invalid_response')
        if '<think>' in content or '</think>' in content: raise ModelError('model_invalid_response')
        normalized=[]
        for item in calls:
            function=item['function']
            if not all(isinstance(value,str) for value in (item['id'],function['name'],function['arguments'])):
                raise ModelError('model_invalid_response')
            call={'id':item['id'],'type':'function','function':{'name':function['name'],'arguments':function['arguments']}}
            extra=item.get('extra_content',{})
            google=extra.get('google',{}) if isinstance(extra,dict) else {}
            signature=google.get('thought_signature') if isinstance(google,dict) else None
            if isinstance(signature,str) and len(signature)<=8192:
                call['extra_content']={'google':{'thought_signature':signature}}
            normalized.append(call)
        usage={key:value for key,value in result.get('usage',{}).items()
               if key in ('prompt_tokens','completion_tokens','total_tokens') and type(value) is int and value>=0}
        return {'content':content,'tool_calls':normalized,'model':model,'usage':usage,
                'duration_ms':round((time.monotonic()-started)*1000)}
    except (KeyError,IndexError,TypeError,AttributeError): raise ModelError('model_invalid_response') from None


class CompatibleProvider:
    def __init__(self, *, api_key, model, endpoint, provider, transport=None):
        self.api_key,self.model,self.endpoint,self.provider,self.transport=api_key,model,endpoint,provider,transport

    def complete(self,messages,*,tools=None,max_tokens=1024):
        if not self.api_key: raise ModelError('model_not_configured')
        if len(json.dumps(messages,ensure_ascii=False))>40000: raise ModelError('model_input_budget_exceeded')
        payload={'model':self.model,'messages':messages,'stream':False,'max_tokens':min(max_tokens,4096),'temperature':0.3}
        if tools:payload.update(tools=tools,tool_choice='auto')
        if self.provider=='google': payload['reasoning_effort']='low'
        started=time.monotonic()
        result=provider_json(self.endpoint,payload,self.api_key,transport=self.transport,timeout_seconds=90)
        return normalize_response(result,self.model,started)
