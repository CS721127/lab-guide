import asyncio
from uuid import UUID

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.exc import OperationalError

from labguide_api import main
from labguide_api.database import DatabaseConfigurationError


def request_readiness():
    async def request():
        async with AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://127.0.0.1",
        ) as client:
            return await client.get("/ready")
    return asyncio.run(request())


def test_ready_when_database_probe_succeeds(monkeypatch):
    monkeypatch.setattr(main, "check_database", lambda: None)
    response = request_readiness()
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready", "service": "labguide-api", "database": "ok",
    }
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("failure", [
    DatabaseConfigurationError("sensitive-sentinel"),
    OperationalError("SELECT probe", {}, Exception("sensitive-sentinel")),
], ids=["missing_configuration", "database_unavailable"])
def test_unready_is_explicit_and_does_not_expose_details(monkeypatch, failure):
    def unavailable():
        raise failure
    monkeypatch.setattr(main, "check_database", unavailable)
    response = request_readiness()
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "database_unavailable"
    assert error["message"] == "Database is not ready."
    assert UUID(error["trace_id"])
    assert "sensitive-sentinel" not in response.text
    assert response.headers["cache-control"] == "no-store"
