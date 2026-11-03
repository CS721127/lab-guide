import httpx
import pytest
from labguide_api import embeddings
from labguide_api.nvidia import NvidiaClient,ModelError


def test_unverified_chat_model_is_rejected_before_any_network_request():
    calls=[]
    with pytest.raises(ModelError,match='model_not_approved_free'):
        client=NvidiaClient('synthetic-secret','unverified-or-paid-model',
            transport=httpx.MockTransport(lambda request:calls.append(request)))
        client.complete([{'role':'user','content':'test'}])
    assert not calls


def test_unverified_embedding_model_is_rejected_before_dispatch(monkeypatch):
    calls=[]
    monkeypatch.setattr(embeddings,'MODEL','unverified-or-paid-model')
    monkeypatch.setattr(embeddings,'model_settings',lambda:{'api_key':'synthetic-secret'})
    def serve(request):
        calls.append(request)
        return httpx.Response(200,json={'data':[{'index':0,'embedding':[0.1]*512}]})
    with pytest.raises(ModelError,match='model_not_approved_free'):
        embeddings.embed(['公开文本'],'passage',transport=httpx.MockTransport(serve))
    assert not calls
