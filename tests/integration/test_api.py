"""
Integration tests for API endpoints.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """Test health check endpoint."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_root_endpoint(client: AsyncClient):
    """Test root endpoint."""
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Hotel CRM Agent API"
    assert "version" in data


@pytest.mark.asyncio
async def test_agent_types_endpoint(client: AsyncClient):
    """Test agent types listing endpoint."""
    response = await client.get("/api/v1/agents/types")
    assert response.status_code == 200
    data = response.json()
    assert "agent_types" in data
    assert len(data["agent_types"]) > 0


@pytest.mark.asyncio
async def test_workflow_types_endpoint(client: AsyncClient):
    """Test workflow types listing endpoint."""
    response = await client.get("/api/v1/workflows/types")
    assert response.status_code == 200
    data = response.json()
    assert "workflow_types" in data
    assert len(data["workflow_types"]) > 0


@pytest.mark.asyncio
async def test_hitl_pending_endpoint(client: AsyncClient):
    """Test HITL pending approvals endpoint."""
    response = await client.get("/api/v1/hitl/pending")
    assert response.status_code == 200
    data = response.json()
    assert "pending_approvals" in data
    assert "count" in data


@pytest.mark.asyncio
async def test_invalid_agent_type(client: AsyncClient):
    """Test error handling for invalid agent type."""
    response = await client.post(
        "/api/v1/agents/execute",
        json={
            "agent_type": "invalid_agent",
            "message": "Hello",
        },
    )
    assert response.status_code == 400
    data = response.json()
    assert "error" in data
