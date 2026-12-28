"""Tests of the health check endpoint."""

import pytest
from httpx import ASGITransport, AsyncClient

from checkmate.common.config import ApiSettings, Settings
from checkmate.main import create_app


@pytest.mark.anyio
@pytest.mark.parametrize("docs_enabled", [True, False])
async def test_health_answers_up(docs_enabled: bool) -> None:
    """FR-INIT-01: 200 and `{"status":"UP"}` in JSON, with and without the documentation."""
    app = create_app(Settings(api=ApiSettings(docs_enabled=docs_enabled)))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "UP"}
