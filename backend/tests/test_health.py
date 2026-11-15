import logging

import pytest
from httpx import AsyncClient

from app.core.database import get_db
from app.main import app


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    """GET /health returns 200 OK with app info and database connected."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "RealEstateAI"
    assert data["database"] == "connected"


@pytest.mark.asyncio
async def test_health_check_db_failure_returns_503_without_leaking_details(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
):
    """
    When database connectivity fails, GET /health returns HTTP 503 with zero
    internal exception details while logging redacted diagnostics server-side.
    """

    class _BrokenSession:
        async def execute(self, *_args, **_kwargs):
            raise ConnectionRefusedError(
                "Connection refused: postgresql+asyncpg://postgres:TopSecretPass@internal-db:5432/prod_db"
            )

        async def rollback(self):
            return None

    async def _broken_get_db():
        yield _BrokenSession()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _broken_get_db
    try:
        with caplog.at_level(logging.ERROR, logger="app.health"):
            response = await client.get("/health")
    finally:
        if previous_override is not None:
            app.dependency_overrides[get_db] = previous_override
        else:
            app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    body = response.json()
    assert body == {
        "status": "degraded",
        "app": "RealEstateAI",
        "database": "unavailable",
    }
    raw_body = response.text
    assert "TopSecretPass" not in raw_body
    assert "ConnectionRefusedError" not in raw_body
    assert "internal-db" not in raw_body

    assert any("Database health check failed" in rec.message for rec in caplog.records)
    assert all("TopSecretPass" not in rec.message for rec in caplog.records)
