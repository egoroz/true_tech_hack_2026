import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch
from src.main import app

@pytest.mark.asyncio
async def test_health_check():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

@pytest.mark.asyncio
@patch("src.api.router.pipeline.ainvoke")
async def test_generate_success(mock_ainvoke):
    # Имитируем успешное прохождение графа LangGraph
    mock_ainvoke.return_value = {"final_code": "return true"}
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/generate", json={"prompt": "test prompt"})
        
    assert response.status_code == 200
    assert response.json()["code"] == "return true"
    mock_ainvoke.assert_called_once()

@pytest.mark.asyncio
@patch("src.api.router.pipeline.ainvoke")
async def test_generate_pipeline_error(mock_ainvoke):
    # Имитируем падение агентов внутри графа
    mock_ainvoke.side_effect = Exception("Ollama is down")
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/generate", json={"prompt": "test prompt"})
        
    assert response.status_code == 500
    assert "Ollama is down" in response.json()["detail"]