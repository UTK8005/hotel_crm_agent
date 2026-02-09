"""
Generic CRM adapter for integration with CRM systems.
"""

from typing import Any

import structlog

from src.core.config import settings
from src.core.exceptions import CRMIntegrationError
from src.integrations.base import BaseAdapter, IntegrationConfig

logger = structlog.get_logger(__name__)


class CRMAdapter(BaseAdapter):
    """
    Generic CRM adapter supporting common CRM operations.

    Can be extended for specific CRM systems (Salesforce, HubSpot, etc.)
    """

    def __init__(self, config: IntegrationConfig | None = None):
        if config is None:
            config = IntegrationConfig(
                name="crm",
                base_url=settings.crm_api_base_url or "http://localhost:8001",
                api_key=settings.crm_api_key,
            )
        super().__init__(config)

    # Entity mapping for different CRMs
    ENTITY_MAP = {
        "contacts": "/api/v1/contacts",
        "leads": "/api/v1/leads",
        "accounts": "/api/v1/accounts",
        "opportunities": "/api/v1/opportunities",
        "activities": "/api/v1/activities",
        "notes": "/api/v1/notes",
        "tasks": "/api/v1/tasks",
    }

    def _get_endpoint(self, entity: str) -> str:
        """Get API endpoint for entity."""
        endpoint = self.ENTITY_MAP.get(entity)
        if not endpoint:
            raise CRMIntegrationError(f"Unknown entity type: {entity}")
        return endpoint

    async def fetch(
        self,
        entity: str,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch entities from CRM."""
        endpoint = self._get_endpoint(entity)
        try:
            response = await self._request("GET", endpoint, params=filters)
            return response.get("data", [])
        except Exception as e:
            raise CRMIntegrationError(f"Failed to fetch {entity}: {str(e)}")

    async def fetch_one(
        self,
        entity: str,
        entity_id: str,
    ) -> dict[str, Any] | None:
        """Fetch single entity from CRM."""
        endpoint = f"{self._get_endpoint(entity)}/{entity_id}"
        try:
            response = await self._request("GET", endpoint)
            return response.get("data")
        except Exception as e:
            logger.warning(f"Entity not found: {entity}/{entity_id}")
            return None

    async def create(
        self,
        entity: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Create entity in CRM."""
        endpoint = self._get_endpoint(entity)
        try:
            response = await self._request("POST", endpoint, data=data)
            return response.get("data", {})
        except Exception as e:
            raise CRMIntegrationError(f"Failed to create {entity}: {str(e)}")

    async def update(
        self,
        entity: str,
        entity_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Update entity in CRM."""
        endpoint = f"{self._get_endpoint(entity)}/{entity_id}"
        try:
            response = await self._request("PUT", endpoint, data=data)
            return response.get("data", {})
        except Exception as e:
            raise CRMIntegrationError(f"Failed to update {entity}/{entity_id}: {str(e)}")

    async def delete(
        self,
        entity: str,
        entity_id: str,
    ) -> bool:
        """Delete entity from CRM."""
        endpoint = f"{self._get_endpoint(entity)}/{entity_id}"
        try:
            await self._request("DELETE", endpoint)
            return True
        except Exception as e:
            logger.error(f"Failed to delete {entity}/{entity_id}: {str(e)}")
            return False

    # CRM-specific methods

    async def get_contact_by_email(self, email: str) -> dict[str, Any] | None:
        """Get contact by email address."""
        contacts = await self.fetch("contacts", {"email": email})
        return contacts[0] if contacts else None

    async def get_lead_by_email(self, email: str) -> dict[str, Any] | None:
        """Get lead by email address."""
        leads = await self.fetch("leads", {"email": email})
        return leads[0] if leads else None

    async def create_activity(
        self,
        contact_id: str,
        activity_type: str,
        description: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create an activity record."""
        return await self.create(
            "activities",
            {
                "contact_id": contact_id,
                "type": activity_type,
                "description": description,
                "metadata": metadata or {},
            },
        )

    async def create_note(
        self,
        entity_type: str,
        entity_id: str,
        content: str,
    ) -> dict[str, Any]:
        """Create a note on an entity."""
        return await self.create(
            "notes",
            {
                "entity_type": entity_type,
                "entity_id": entity_id,
                "content": content,
            },
        )

    async def create_task(
        self,
        assigned_to: str,
        title: str,
        description: str | None = None,
        due_date: str | None = None,
        related_entity: str | None = None,
        related_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a task."""
        return await self.create(
            "tasks",
            {
                "assigned_to": assigned_to,
                "title": title,
                "description": description,
                "due_date": due_date,
                "related_entity": related_entity,
                "related_id": related_id,
            },
        )

    async def update_lead_score(
        self,
        lead_id: str,
        score: int,
    ) -> dict[str, Any]:
        """Update lead score."""
        return await self.update("leads", lead_id, {"score": score})

    async def convert_lead_to_contact(
        self,
        lead_id: str,
    ) -> dict[str, Any]:
        """Convert a lead to a contact."""
        endpoint = f"{self._get_endpoint('leads')}/{lead_id}/convert"
        try:
            response = await self._request("POST", endpoint)
            return response.get("data", {})
        except Exception as e:
            raise CRMIntegrationError(f"Failed to convert lead: {str(e)}")


# Factory function
def get_crm_adapter() -> CRMAdapter:
    """Get CRM adapter instance."""
    return CRMAdapter()
