import pytest

@pytest.mark.asyncio
async def test_health_check(client):
    """
    Tests that the FastAPI application is alive and responding.
    """
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_readiness_distinct_from_liveness(client):
    response = await client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["ready"] is False
    assert response.headers["X-Request-ID"]


async def test_stream_contract():
    import json
    from app.schemas.events import frames

    async def broken():
        yield 'data: {"model": "demo"}'
        yield 'data: {"token": "ok"}'
        raise ValueError("private")

    events = [json.loads(frame[6:]) async for frame in frames(broken())]
    assert [event["type"] for event in events] == ["meta", "token", "error", "done"]
    assert "private" not in str(events)
