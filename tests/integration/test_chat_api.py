async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_chat_missing_question_returns_422(client):
    response = await client.post("/api/v1/chat", json={})
    assert response.status_code == 422


async def test_chat_empty_question_returns_422(client):
    response = await client.post("/api/v1/chat", json={"question": ""})
    assert response.status_code == 422


async def test_chat_invalid_k_returns_422(client):
    response = await client.post("/api/v1/chat", json={"question": "What is MQTT?", "k": 0})
    assert response.status_code == 422


async def test_ingest_accepted(client):
    response = await client.post(
        "/api/v1/ingest",
        json={"url": "http://example.com/docs", "source": "test", "max_pages": 1},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "accepted"
    assert data["url"] == "http://example.com/docs"


async def test_admin_stats_shape(client):
    response = await client.get("/api/v1/admin/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_chunks" in data
    assert "by_source" in data
    assert isinstance(data["by_source"], list)
