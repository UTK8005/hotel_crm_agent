"""
Base adapter classes for external integrations.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from src.core.config import settings
from src.observability import metrics
from src.resilience import circuit_breaker, retry

logger = structlog.get_logger(__name__)


@dataclass
class IntegrationConfig:
    """Configuration for an integration."""

    name: str
    base_url: str
    api_key: str | None = None
    timeout: float = 30.0
    retry_attempts: int = 3


class BaseAdapter(ABC):
    """
    Abstract base class for all integration adapters.
    """

    config: IntegrationConfig

    def __init__(self, config: IntegrationConfig):
        self.config = config
        self._client: httpx.AsyncClient | None = None

    async def connect(self) -> None:
        """Initialize the connection."""
        self._client = httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=self.config.timeout,
            headers=self._get_headers(),
        )
        logger.info("Integration connected", name=self.config.name)

    async def disconnect(self) -> None:
        """Close the connection."""
        if self._client:
            await self._client.aclose()
            self._client = None
        logger.info("Integration disconnected", name=self.config.name)

    def _get_headers(self) -> dict[str, str]:
        """Get default headers for requests."""
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    @retry(max_attempts=3)
    @circuit_breaker(name="integration")
    async def _request(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make an HTTP request with retry and circuit breaker."""
        import time

        if not self._client:
            await self.connect()

        start = time.perf_counter()
        success = False

        try:
            response = await self._client.request(
                method=method,
                url=endpoint,
                json=data,
                params=params,
            )
            response.raise_for_status()
            success = True
            return response.json()

        except httpx.HTTPStatusError as e:
            logger.error(
                "Integration HTTP error",
                name=self.config.name,
                status=e.response.status_code,
                endpoint=endpoint,
            )
            raise

        except Exception as e:
            logger.error(
                "Integration request failed",
                name=self.config.name,
                endpoint=endpoint,
                error=str(e),
            )
            raise

        finally:
            duration = time.perf_counter() - start
            metrics.record_integration_request(
                integration=self.config.name,
                operation=f"{method}:{endpoint}",
                success=success,
                duration_seconds=duration,
            )

    @abstractmethod
    async def fetch(
        self,
        entity: str,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch entities from the integration."""
        pass

    @abstractmethod
    async def fetch_one(
        self,
        entity: str,
        entity_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single entity by ID."""
        pass

    @abstractmethod
    async def create(
        self,
        entity: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Create a new entity."""
        pass

    @abstractmethod
    async def update(
        self,
        entity: str,
        entity_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Update an existing entity."""
        pass

    @abstractmethod
    async def delete(
        self,
        entity: str,
        entity_id: str,
    ) -> bool:
        """Delete an entity."""
        pass

    async def health_check(self) -> bool:
        """Check if the integration is healthy."""
        try:
            await self._request("GET", "/health")
            return True
        except Exception:
            return False


class MockAdapter(BaseAdapter):
    """
    Mock adapter for testing and development.
    """

    def __init__(self, name: str = "mock"):
        super().__init__(
            IntegrationConfig(
                name=name,
                base_url="http://localhost:8000",
            )
        )
        self._data: dict[str, dict[str, Any]] = {}

    async def connect(self) -> None:
        logger.info("Mock adapter connected")

    async def disconnect(self) -> None:
        logger.info("Mock adapter disconnected")

    async def fetch(
        self,
        entity: str,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        entities = list(self._data.get(entity, {}).values())
        if filters:
            for key, value in filters.items():
                entities = [e for e in entities if e.get(key) == value]
        return entities

    async def fetch_one(
        self,
        entity: str,
        entity_id: str,
    ) -> dict[str, Any] | None:
        return self._data.get(entity, {}).get(entity_id)

    async def create(
        self,
        entity: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        from uuid import uuid4

        entity_id = data.get("id", str(uuid4()))
        data["id"] = entity_id

        if entity not in self._data:
            self._data[entity] = {}
        self._data[entity][entity_id] = data

        return data

    async def update(
        self,
        entity: str,
        entity_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        if entity in self._data and entity_id in self._data[entity]:
            self._data[entity][entity_id].update(data)
            return self._data[entity][entity_id]
        raise KeyError(f"Entity not found: {entity}/{entity_id}")

    async def delete(
        self,
        entity: str,
        entity_id: str,
    ) -> bool:
        if entity in self._data and entity_id in self._data[entity]:
            del self._data[entity][entity_id]
            return True
        return False
