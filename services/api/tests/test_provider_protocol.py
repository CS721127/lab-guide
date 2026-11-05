import httpx
import pytest

from labguide_api.nvidia import ModelError
from labguide_api.provider_http import provider_json


def test_rate_limit_has_bounded_retry_after():
    transport = httpx.MockTransport(lambda request: httpx.Response(429, headers={'Retry-After': '120'}))
    with pytest.raises(ModelError) as stopped:
        provider_json('https://example.invalid', {}, 'fake', transport=transport)
    assert stopped.value.code == 'model_rate_limited'
    assert stopped.value.retry_after == 120


def test_safety_failure_is_not_a_transient_service_failure():
    transport = httpx.MockTransport(lambda request: httpx.Response(400, json={'error': {'code': 'content_policy_violation'}}))
    with pytest.raises(ModelError) as stopped:
        provider_json('https://example.invalid', {}, 'fake', transport=transport)
    assert stopped.value.code == 'model_safety_refusal'


@pytest.mark.parametrize('provider,endpoint',[
    ('google','https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'),
    ('groq','https://api.groq.com/openai/v1/chat/completions')])
def test_compatible_provider_preserves_only_visible_answer_and_tool_state(provider,endpoint):
    import json
    from labguide_api.chat_provider import CompatibleProvider
    def serve(request):
        body=json.loads(request.content)
        assert str(request.url)==endpoint and body['max_tokens']==4096
        assert body['tools'][0]['function']['name']=='retrieve_materials'
        return httpx.Response(200,json={'choices':[{'finish_reason':'tool_calls','message':{
            'reasoning_content':'private reasoning','content':None,'tool_calls':[{'id':'t1','type':'function',
            'function':{'name':'retrieve_materials','arguments':'{"query":"EOF"}'},'extra_content':{'google':{'thought_signature':'opaque-state'},'reasoning_content':'private reasoning'}}]}}]})
    client=CompatibleProvider(api_key='fake',model='test',endpoint=endpoint,provider=provider,transport=httpx.MockTransport(serve))
    response=client.complete([{'role':'user','content':'test'}],tools=[{'type':'function','function':{'name':'retrieve_materials'}}],max_tokens=9999)
    assert response['tool_calls'][0]['extra_content']['google']['thought_signature']=='opaque-state'
    assert 'private reasoning' not in str(response)


def test_content_filter_cannot_be_interpreted_as_an_empty_answer():
    from labguide_api.chat_provider import normalize_response
    import time
    with pytest.raises(ModelError,match='model_safety_refusal'):
        normalize_response({'choices':[{'finish_reason':'content_filter','message':{}}]},'test',time.monotonic())


def test_invalid_provider_json_is_a_visible_model_error():
    transport=httpx.MockTransport(lambda request:httpx.Response(200,text='invalid json'))
    with pytest.raises(ModelError,match='model_invalid_response'):
        provider_json('https://example.invalid',{},'fake',transport=transport)
