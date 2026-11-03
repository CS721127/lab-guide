import asyncio
import time
import httpx
import pytest
from labguide_api.nvidia import ModelError


def test_small_chunks_cannot_keep_a_provider_request_alive_forever():
    from labguide_api.provider_http import provider_json
    closed=[]
    class Trickle(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(20):
                await asyncio.sleep(0.01)
                yield b' '
        async def aclose(self):closed.append(True)
    transport=httpx.MockTransport(lambda request:httpx.Response(200,stream=Trickle()))
    started=time.monotonic()
    with pytest.raises(ModelError,match='model_timeout'):
        provider_json('https://integrate.api.nvidia.com/v1/embeddings',{},'synthetic',
            transport=transport,timeout_seconds=0.05,response_limit=1024)
    assert time.monotonic()-started<0.3 and closed
