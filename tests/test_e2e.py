import pytest
from httpx import AsyncClient, ASGITransport
from src.main import app

@pytest.mark.slow
@pytest.mark.asyncio
async def test_e2e_full_generation():
    payload = {"prompt": "Сложи переменные a и b из wf.vars"}
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=300.0) as ac:
        response = await ac.post("/generate", json=payload)
        
    assert response.status_code == 200
    data = response.json()
    assert "code" in data
    assert "wf.vars.a" in data["code"]
    assert "wf.vars.b" in data["code"]