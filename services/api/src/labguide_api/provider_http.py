"""同步服务入口，内部异步I/O提供覆盖整个HTTP请求的总期限。"""
import asyncio
import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import httpx
from labguide_api.nvidia import ModelError


def retry_delay(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try: seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError): return 60
    import math
    return min(86400, max(1, seconds)) if math.isfinite(seconds) else 60


def provider_json(endpoint,payload,api_key,*,transport=None,timeout_seconds=90,response_limit=262144,
                  unavailable_code='model_unavailable',large_code='model_response_too_large'):
    async def receive():
        async with asyncio.timeout(timeout_seconds):
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds,connect=min(10,timeout_seconds)),
                transport=transport,follow_redirects=False,trust_env=False) as client:
                async with client.stream('POST',endpoint,headers={'Authorization':'Bearer '+api_key},json=payload) as response:
                    if response.status_code!=200:
                        code={401:'model_authentication_failed',403:'model_access_denied',429:'model_rate_limited'}.get(
                            response.status_code,unavailable_code if response.status_code>=500 else 'model_request_rejected')
                        # 只读取有限错误体中的已知分类，不保存供应商原始错误（可能回显输入）。
                        error_body=bytearray()
                        async for chunk in response.aiter_bytes():
                            error_body.extend(chunk)
                            if len(error_body)>8192: break
                        try:
                            error=json.loads(error_body).get('error',{})
                            if error.get('code') in ('content_policy_violation','content_filter','SAFETY'):
                                code='model_safety_refusal'
                        except (ValueError,TypeError,AttributeError): pass
                        raise ModelError(code,retry_after=retry_delay(response.headers.get('retry-after')) if response.status_code==429 else None)
                    data=bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data)>response_limit:raise ModelError(large_code)
                    return json.loads(data)
    try:return asyncio.run(receive())
    except json.JSONDecodeError:raise ModelError('model_invalid_response') from None
    except (TimeoutError,httpx.TimeoutException):raise ModelError('model_timeout') from None
    except httpx.HTTPError:raise ModelError('model_transport_unknown') from None
