"""仅服务端读取固定官方端点；一个服务商一个配额域，不按Key分片。"""
import json
import os
from hashlib import sha256

from dotenv import dotenv_values

from labguide_api.database import ROOT
from labguide_api.chat_provider import CompatibleProvider
from labguide_api.nvidia import ModelError, NvidiaClient, QUICK_MODEL, require_free_model

OFFICIAL = {
    'google': ('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', 'GEMINI_API_KEY'),
    'groq': ('https://api.groq.com/openai/v1/chat/completions', 'GROQ_API_KEY'),
    'nvidia': ('https://integrate.api.nvidia.com/v1/chat/completions', 'NVIDIA_API_KEY'),
}
MODELS={'google':{'gemini-3.8-flash'},'groq':{'openai/gpt-oss-20b'},'nvidia':{'minimaxai/minimax-m3.1-flash'}}


def providers():
    try:
        policy=json.loads((ROOT/'deploy/llm-providers.json').read_text())
        specs=policy['providers']
        if len({s['id'] for s in specs})!=len(specs): raise ValueError()
        for spec in specs:
            if (spec['endpoint'],spec['key_env'])!=OFFICIAL[spec['id']]: raise ValueError()
            if spec['model'] not in MODELS[spec['id']]: raise ValueError()
            if 'quick_model' in spec and (spec['id']!='nvidia' or spec['quick_model']!=QUICK_MODEL): raise ValueError()
            if not all(type(spec[key]) is int and spec[key]>0 for key in ('rpm','rpd','tpm','tpd')): raise ValueError()
        return specs
    except (OSError,ValueError,KeyError,TypeError): raise ModelError('gateway_policy_invalid') from None


def credential(spec):
    local=dotenv_values(ROOT/'.env',interpolate=False)
    return os.environ.get(spec['key_env'],local.get(spec['key_env']) or '')


def free_confirmed(spec):
    if spec['id']=='nvidia':
        require_free_model(spec['model'],'chat',spec['endpoint'])
        return True
    name=f"LABGUIDE_{spec['id'].upper()}_FREE_TIER_CONFIRMED"
    return os.environ.get(name,dotenv_values(ROOT/'.env',interpolate=False).get(name))=='1'


def quality_approved(spec):
    if spec['id']=='nvidia' and spec['quality']=='existing_local_baseline': return True
    # 评审文件由维护者存放，不能从学生请求开启。报告变化后自动失效。
    try:
        approval=json.loads((ROOT/f".local/provider-quality/{spec['id']}.json").read_text())
        report_path=(ROOT/approval['report']).resolve()
        report_path.relative_to((ROOT/'docs/reports').resolve())
        raw=report_path.read_bytes()
        report=json.loads(raw)
        from labguide_api.provider_quality import validate_quality_review
        return (approval['sha256']==sha256(raw).hexdigest() and report['provider']==spec['id'] and
            report['model']==spec['model'] and validate_quality_review(report))
    except (OSError,ValueError,KeyError,TypeError): return False


def make_provider(spec):
    if spec['id']=='nvidia': return NvidiaClient(credential(spec),spec['model'])
    return CompatibleProvider(api_key=credential(spec),model=spec['model'],endpoint=spec['endpoint'],provider=spec['id'])
