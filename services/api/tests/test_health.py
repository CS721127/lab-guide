import asyncio

from httpx import ASGITransport, AsyncClient

from labguide_api.main import app


def test_health_reports_api_liveness_without_external_services():
    async def request_health():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1",
        ) as client:
            return await client.get("/health")

    response = asyncio.run(request_health())

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "labguide-api"}
    assert response.headers["cache-control"] == "no-store"
