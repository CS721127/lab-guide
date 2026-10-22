"""Boundary checks stay offline: invalid input must not reach PostgreSQL."""

import asyncio
import json
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
import pytest

from labguide_api.main import app


def request(method, path, **kwargs):
    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(send())


def test_create_requires_a_stable_intent_key():
    response = request("POST", "/sessions", json={
        "exercise_id": "c-file-001", "exercise_version": "1.0.0",
    })
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("code", ["中" * 21846, "a" * 65537, "\0", "\ud800"],
                         ids=["multibyte_over_limit", "ascii_over_limit", "nul", "invalid_unicode"])
def test_invalid_source_is_rejected_before_storage(code):
    response = request("PUT", f"/sessions/{uuid4()}/workspace",
        headers={"Idempotency-Key": str(uuid4()), "Content-Type": "application/json"},
        content=json.dumps({"code": code, "expected_workspace_version_id": None}))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "input" not in response.json()["error"]


def test_browser_cannot_supply_an_owner():
    response = request("POST", "/sessions", headers={"Idempotency-Key": str(uuid4())},
        json={"exercise_id": "c-file-001", "exercise_version": "1.0.0", "owner_id": str(uuid4())})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_unrecognized_host_cannot_read_local_sessions():
    response = request("GET", "/health", headers={"Host": "untrusted.example"})
    assert response.status_code == 400


def test_external_origin_cannot_preflight_a_write():
    response = request("OPTIONS", "/sessions", headers={
        "Origin": "https://untrusted.example", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,idempotency-key",
    })
    assert "access-control-allow-origin" not in response.headers
