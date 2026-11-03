import json
import httpx
import pytest
from labguide_api import embeddings
from labguide_api.nvidia import ModelError


def test_embeddings_use_fixed_official_endpoint_and_expected_dimensions(monkeypatch):
    monkeypatch.setattr(embeddings,'model_settings',lambda:{'api_key':'synthetic-secret'})
    def handler(request):
        assert str(request.url)==embeddings.ENDPOINT
        body=json.loads(request.content)
        assert body['input_type']=='passage' and body['dimensions']==512
        return httpx.Response(200,json={'data':[{'index':0,'embedding':[0.1]*512}],'usage':{'total_tokens':9}})
    result=embeddings.embed(['公开资料'],'passage',transport=httpx.MockTransport(handler))
    assert len(result['vectors'][0])==512 and result['usage']['total_tokens']==9
    assert 'synthetic-secret' not in str(result)


def test_embedding_errors_and_nonfinite_vectors_are_rejected(monkeypatch):
    monkeypatch.setattr(embeddings,'model_settings',lambda:{'api_key':'synthetic-secret'})
    with pytest.raises(ModelError,match='model_rate_limited'):
        embeddings.embed(['q'],'query',transport=httpx.MockTransport(lambda request:httpx.Response(429,text='synthetic-secret')))
    with pytest.raises(ModelError,match='embedding_invalid_response'):
        embeddings.vector_literal([float('nan')]*512)
