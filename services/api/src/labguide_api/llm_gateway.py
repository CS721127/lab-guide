"""本地可替换网关：逻辑去重、物理计费边界、合规故障切换。"""
import json
from datetime import timedelta
from uuid import uuid4, uuid5

from sqlalchemy import Column, DateTime, Integer, String, Table, Uuid, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert

from labguide_api.database import app_engine
from labguide_api.learning import canonical_hash
from labguide_api.model_budget import requests, reserved_call, daily_limit
from labguide_api.model_budget import today_usage
from labguide_api.nvidia import ModelError, require_free_model
from labguide_api.provider_registry import providers, credential, free_confirmed, quality_approved, make_provider
from labguide_api.tables import metadata

calls=Table('gateway_calls',metadata,Column('id',Uuid,primary_key=True),Column('owner_id',Uuid),
    Column('request_sha256',String(64)),Column('status',String(16)),Column('response',JSONB),
    Column('error_code',String(64)),Column('created_at',DateTime(timezone=True)))
health=Table('provider_health',metadata,Column('provider',String(16),primary_key=True),
    Column('cooldown_until',DateTime(timezone=True)),Column('blocked_reason',String(64)),
    Column('latency_ms',Integer),Column('updated_at',DateTime(timezone=True)))
DAY=text("date_trunc('day', CURRENT_TIMESTAMP AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'")
MINUTE=text("CURRENT_TIMESTAMP - INTERVAL '60 seconds'")
TRANSIENT={'model_rate_limited','model_unavailable','model_authentication_failed','model_access_denied'}
SKIPPABLE={'provider_cooling_down','provider_disabled','provider_daily_limit','provider_minute_limit','provider_token_limit'}


def owner_limit(connection,owner):
    from labguide_api.auth import users,LOCAL_OWNER_ID
    role=connection.execute(select(users.c.role).where(users.c.id==owner)).scalar_one_or_none()
    return daily_limit() if role=='teacher' or owner==LOCAL_OWNER_ID else 15


def quota_spec(name): return next(spec for spec in providers() if spec['id']==name)


def eligible_specs(allowed):
    return [spec for spec in providers() if spec['id'] in allowed and credential(spec) and free_confirmed(spec) and quality_approved(spec)]


def estimated_tokens(messages,tools,max_tokens):
    # UTF-8字节数按一字节一token保守预留，包含工具定义/输出上限/协议余量；不冒充精确tokenizer。
    return len(json.dumps({'messages':messages,'tools':tools},ensure_ascii=False).encode())+max_tokens+512


def admit_provider(connection,owner,spec,tokens):
    name=spec['id']
    row=connection.execute(select(health).where(health.c.provider==name)).mappings().one_or_none()
    now=connection.execute(select(func.clock_timestamp())).scalar_one()
    if row and row['blocked_reason']: raise ModelError('provider_disabled')
    if row and row['cooldown_until'] and row['cooldown_until']>now: raise ModelError('provider_cooling_down')
    today=connection.execute(select(func.count()).select_from(requests).where(requests.c.owner_id==owner,
        requests.c.created_at>=DAY)).scalar_one()
    if today>=owner_limit(connection,owner): raise ModelError('student_model_budget_exhausted')
    for since,request_cap,token_cap,code in ((DAY,spec['rpd'],spec['tpd'],'provider_daily_limit'),
        (MINUTE,spec['rpm'],spec['tpm'],'provider_minute_limit')):
        count,total=connection.execute(select(func.count(),func.coalesce(func.sum(requests.c.reserved_tokens),0)).where(
            requests.c.provider==name,requests.c.created_at>=since)).one()
        if count>=request_cap: raise ModelError(code)
        if total+tokens>token_cap: raise ModelError('provider_token_limit')


def update_health(name,*,error=None,duration=None):
    with app_engine().begin() as connection:
        # 与额度预留使用同一锁，防止刚返回的限流被另一进程忽略。
        connection.execute(text('SELECT pg_advisory_xact_lock(35423701)'))
        connection.execute(pg_insert(health).values(provider=name).on_conflict_do_nothing())
        values={'updated_at':func.clock_timestamp()}
        if error:
            if error.code in ('model_authentication_failed','model_access_denied'):values['blocked_reason']=error.code
            else:values['cooldown_until']=func.clock_timestamp()+timedelta(seconds=error.retry_after or 30)
        elif duration is not None:
            old=connection.execute(select(health.c.latency_ms).where(health.c.provider==name)).scalar_one_or_none()
            values['latency_ms']=round(duration if old is None else .7*old+.3*duration)
        connection.execute(update(health).where(health.c.provider==name).values(**values))


def ranked(specs):
    with app_engine().connect() as connection:
        rows={row['provider']:row for row in connection.execute(select(health)).mappings()}
        usage=dict(connection.execute(select(requests.c.provider,func.count()).where(requests.c.created_at>=DAY)
            .group_by(requests.c.provider)).all())
    # 质量先筛选；合格池内优先保留额度余量，延迟与主备顺序用于打破接近的排序。
    return sorted(specs,key=lambda spec:(round(usage.get(spec['id'],0)/spec['rpd'],1),
        round((rows.get(spec['id'],{}).get('latency_ms') or 60000)/30000),spec['priority']))


def status(connection,owner):
    states={row['provider']:row for row in connection.execute(select(health)).mappings()}
    now=connection.execute(select(func.clock_timestamp())).scalar_one()
    items=[]
    for spec in providers():
        configured=bool(credential(spec)); free=free_confirmed(spec); quality=quality_approved(spec)
        state=states.get(spec['id'],{})
        eligible=configured and free and quality and not state.get('blocked_reason')
        reason='not_configured' if not configured else 'free_tier_unconfirmed' if not free else 'quality_pending' if not quality else \
            state.get('blocked_reason') or ('cooling_down' if state.get('cooldown_until') and state['cooldown_until']>now else 'ready')
        used=connection.execute(select(func.count()).select_from(requests).where(requests.c.provider==spec['id'],requests.c.created_at>=DAY)).scalar_one()
        items.append({'id':spec['id'],'model':spec['model'],'configured':configured,'eligible':eligible,'state':reason,
            'daily_used':used,'local_rpd':spec['rpd'],'local_rpm':spec['rpm'],'local_tpm':spec['tpm'],
            'latency_ms':state.get('latency_ms'),'cooldown_until':state.get('cooldown_until'),
            'quality':spec['quality'] if not quality else 'existing_local_baseline' if spec['id']=='nvidia' else 'reviewed'})
    allowed=[item['id'] for item in items if item['eligible']]
    personal=connection.execute(select(func.count()).select_from(requests).where(requests.c.owner_id==owner,requests.c.created_at>=DAY)).scalar_one()
    from fastapi.encoders import jsonable_encoder
    return jsonable_encoder({'provider':'LabGuide local gateway','configured':bool(allowed),
        'model':'自动调度：'+' / '.join(allowed) if allowed else '暂无可用服务商',
        'daily_used':today_usage(connection),'daily_limit':daily_limit(),'personal_used':personal,'personal_limit':owner_limit(connection,owner),
        'providers':items,'allowed_providers':allowed,'paid_fallback':False,'free_only':True,
        'embedding_provider':'nvidia','notice':'聊天按已告知的合格池调度；NVIDIA还可能接收问题/项目说明与公开资料片段用于检索嵌入。Google免费层内容可能用于改进产品。'})


def generate(owner,messages,*,tools=None,request_id=None,max_tokens=1024,allowed_providers=None,quick=False):
    identifier=request_id or uuid4()
    allowed=sorted(set(allowed_providers or ['nvidia']))
    payload={'messages':messages,'tools':tools,'max_tokens':max_tokens,'allowed_providers':allowed}
    if quick:
        payload['quick']=True
    digest=canonical_hash(payload)
    with app_engine().begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(35423701)'))
        legacy=connection.execute(select(requests).where(requests.c.id==identifier)).mappings().one_or_none()
        if legacy:
            legacy_payload={'messages':messages,'tools':tools,'max_tokens':max_tokens,'model':legacy['model']}
            if legacy['owner_id']!=owner or legacy['request_sha256']!=canonical_hash(legacy_payload) or 'nvidia' not in allowed:
                raise ModelError('model_request_conflict')
            if legacy['status']=='completed':
                return {**legacy['response'],'provider':'nvidia','routing':[{'provider':'nvidia','reason':'legacy_replay'}]}
            raise ModelError(legacy['error_code'] or 'model_request_outcome_unknown')
        previous=connection.execute(select(calls).where(calls.c.id==identifier)).mappings().one_or_none()
        if previous:
            if previous['owner_id']!=owner or previous['request_sha256']!=digest: raise ModelError('model_request_conflict')
            if previous['status']=='completed': return previous['response']
            raise ModelError(previous['error_code'] or 'model_request_outcome_unknown')
        connection.execute(insert(calls).values(id=identifier,owner_id=owner,request_sha256=digest,status='reserved'))
    routing=[]
    attempted=0
    try:
        specs=ranked(eligible_specs(allowed))
        last=ModelError('gateway_no_provider_available')
        for spec in specs:
            if attempted>=2:break
            name=spec['id']
            if quick and spec.get('quick_model'):
                spec={**spec,'model':spec['quick_model']}
                require_free_model(spec['model'],'chat',spec['endpoint'])
            count=estimated_tokens(messages,tools,max_tokens)
            def admit(connection):admit_provider(connection,owner,quota_spec(name),count)
            def invoke():return make_provider(spec).complete(messages,tools=tools,max_tokens=max_tokens)
            try:
                result=reserved_call(owner,{**payload,'provider':name,'model':spec['model']},spec['model'],invoke,
                    request_id=uuid5(identifier,'provider:'+name),provider=name,reserved_tokens=count,admit=admit)
                result={**result,'provider':name,'routing':routing+[{'provider':name,'reason':'completed'}]}
                update_health(name,duration=result.get('duration_ms',0))
                with app_engine().begin() as connection:
                    connection.execute(update(calls).where(calls.c.id==identifier).values(status='completed',response=result))
                return result
            except ModelError as error:
                last=error
                routing.append({'provider':name,'reason':error.code})
                if error.code in SKIPPABLE:continue
                attempted+=1
                if error.code not in TRANSIENT:
                    if error.code in ('model_timeout','model_transport_unknown'):update_health(name,error=error)
                    raise
                update_health(name,error=error)
        raise last
    except ModelError as error:
        error.routing=routing
        with app_engine().begin() as connection:
            connection.execute(update(calls).where(calls.c.id==identifier).values(status='failed',error_code=error.code,
                response={'routing':routing}))
        raise
