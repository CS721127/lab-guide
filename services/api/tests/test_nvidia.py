import httpx
import pytest

from labguide_api.nvidia import NvidiaClient, ModelError, DEFAULT_MODEL, QUICK_MODEL


def test_nvidia_request_is_bounded_and_does_not_persist_hidden_reasoning():
    def serve(request):
        assert request.url == 'https://integrate.api.nvidia.com/v1/chat/completions'
        return httpx.Response(200, json={"model": "test-model", "choices": [{"finish_reason": "stop", "message": {
            "content": "可见提示", "reasoning_content": "不得保存的隐藏推理"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3}})
    client = NvidiaClient('sentinel-secret', DEFAULT_MODEL, transport=httpx.MockTransport(serve))
    result = client.complete([{"role": "user", "content": "question"}])
    assert result['content'] == '可见提示'
    assert '隐藏推理' not in str(result) and 'sentinel-secret' not in str(result)
    assert result['usage']['completion_tokens'] == 3


def test_quick_hints_disable_reasoning_and_keep_output_bounded():
    import json
    def serve(request):
        payload = json.loads(request.content)
        assert payload['model'] == QUICK_MODEL
        assert payload['chat_template_kwargs'] == {'enable_thinking': False}
        assert payload['max_tokens'] == 768
        assert 'tools' not in payload
        return httpx.Response(200, json={'choices': [{
            'finish_reason': 'stop', 'message': {'content': '先检查循环退出条件。'},
        }]})
    client = NvidiaClient('test-only', QUICK_MODEL, transport=httpx.MockTransport(serve))
    assert client.complete([{'role': 'user', 'content': '如何检查'}], max_tokens=768)['content']


@pytest.mark.parametrize('status, code', [(401,'model_authentication_failed'),(429,'model_rate_limited'),(500,'model_unavailable')])
def test_provider_errors_do_not_leak_secrets_or_retry(status, code):
    calls=[]
    def serve(request):
        calls.append(request)
        return httpx.Response(status, text='sentinel-secret provider detail')
    client=NvidiaClient('sentinel-secret',DEFAULT_MODEL,transport=httpx.MockTransport(serve))
    with pytest.raises(ModelError) as failure:
        client.complete([{"role":"user","content":"test"}])
    assert failure.value.code == code and len(calls) == 1
    assert 'sentinel-secret' not in str(failure.value)
