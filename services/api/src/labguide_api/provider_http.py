"""同步服务入口，内部异步I/O提供覆盖整个HTTP请求的总期限。"""
import asyncio
import json
import httpx
from labguide_api.nvidia import ModelError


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
                        raise ModelError(code)
                    data=bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data)>response_limit:raise ModelError(large_code)
                    return json.loads(data)
    try:return asyncio.run(receive())
    except (TimeoutError,httpx.TimeoutException):raise ModelError('model_timeout') from None
    except httpx.HTTPError:raise ModelError(unavailable_code) from None
