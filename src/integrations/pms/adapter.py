"""
Generic PMS (Property Management System) adapter.
"""

from typing import Any

import structlog

from src.core.config import settings
from src.core.exceptions import PMSIntegrationError
from src.integrations.base import BaseAdapter, IntegrationConfig

logger = structlog.get_logger(__name__)


class PMSAdapter(BaseAdapter):
    """
    Generic PMS adapter for hotel property management systems.

    Can be extended for specific PMS systems (Opera, Cloudbeds, Mews, etc.)
    """

    def __init__(self, config: IntegrationConfig | None = None):
        if config is None:
            config = IntegrationConfig(
                name="pms",
                base_url=settings.pms_api_base_url or "http://localhost:8002",
                api_key=settings.pms_api_key,
            )
        super().__init__(config)

    # Entity mapping
    ENTITY_MAP = {
        "reservations": "/api/v1/reservations",
        "guests": "/api/v1/guests",
        "rooms": "/api/v1/rooms",
        "room_types": "/api/v1/room-types",
        "rates": "/api/v1/rates",
        "folios": "/api/v1/folios",
        "charges": "/api/v1/charges",
        "payments": "/api/v1/payments",
    }

    def _get_endpoint(self, entity: str) -> str:
        """Get API endpoint for entity."""
        endpoint = self.ENTITY_MAP.get(entity)
        if not endpoint:
            raise PMSIntegrationError(f"Unknown entity type: {entity}")
        return endpoint

    async def fetch(
        self,
        entity: str,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch entities from PMS."""
        endpoint = self._get_endpoint(entity)
        try:
            response = await self._request("GET", endpoint, params=filters)
            return response.get("data", [])
        except Exception as e:
            raise PMSIntegrationError(f"Failed to fetch {entity}: {str(e)}")

    async def fetch_one(
        self,
        entity: str,
        entity_id: str,
    ) -> dict[str, Any] | None:
        """Fetch single entity from PMS."""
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
        """Create entity in PMS."""
        endpoint = self._get_endpoint(entity)
        try:
            response = await self._request("POST", endpoint, data=data)
            return response.get("data", {})
        except Exception as e:
            raise PMSIntegrationError(f"Failed to create {entity}: {str(e)}")

    async def update(
        self,
        entity: str,
        entity_id: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        """Update entity in PMS."""
        endpoint = f"{self._get_endpoint(entity)}/{entity_id}"
        try:
            response = await self._request("PUT", endpoint, data=data)
            return response.get("data", {})
        except Exception as e:
            raise PMSIntegrationError(f"Failed to update {entity}/{entity_id}: {str(e)}")

    async def delete(
        self,
        entity: str,
        entity_id: str,
    ) -> bool:
        """Delete entity from PMS."""
        endpoint = f"{self._get_endpoint(entity)}/{entity_id}"
        try:
            await self._request("DELETE", endpoint)
            return True
        except Exception as e:
            logger.error(f"Failed to delete {entity}/{entity_id}: {str(e)}")
            return False

    # PMS-specific methods

    async def get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        """Get reservation by ID."""
        return await self.fetch_one("reservations", reservation_id)

    async def get_reservation_by_confirmation(
        self,
        confirmation_number: str,
    ) -> dict[str, Any] | None:
        """Get reservation by confirmation number."""
        reservations = await self.fetch(
            "reservations",
            {"confirmation_number": confirmation_number},
        )
        return reservations[0] if reservations else None

    async def get_arrivals(
        self,
        date: str,
    ) -> list[dict[str, Any]]:
        """Get arrivals for a specific date."""
        return await self.fetch(
            "reservations",
            {"check_in_date": date, "status": "confirmed"},
        )

    async def get_departures(
        self,
        date: str,
    ) -> list[dict[str, Any]]:
        """Get departures for a specific date."""
        return await self.fetch(
            "reservations",
            {"check_out_date": date, "status": "checked_in"},
        )

    async def get_in_house_guests(self) -> list[dict[str, Any]]:
        """Get currently in-house guests."""
        return await self.fetch("reservations", {"status": "checked_in"})

    async def check_in(
        self,
        reservation_id: str,
        room_number: str | None = None,
    ) -> dict[str, Any]:
        """Check in a reservation."""
        endpoint = f"{self._get_endpoint('reservations')}/{reservation_id}/check-in"
        data = {"room_number": room_number} if room_number else {}
        try:
            response = await self._request("POST", endpoint, data=data)
            return response.get("data", {})
        except Exception as e:
            raise PMSIntegrationError(f"Failed to check in: {str(e)}")

    async def check_out(
        self,
        reservation_id: str,
    ) -> dict[str, Any]:
        """Check out a reservation."""
        endpoint = f"{self._get_endpoint('reservations')}/{reservation_id}/check-out"
        try:
            response = await self._request("POST", endpoint)
            return response.get("data", {})
        except Exception as e:
            raise PMSIntegrationError(f"Failed to check out: {str(e)}")

    async def add_charge(
        self,
        reservation_id: str,
        amount: float,
        description: str,
        category: str,
    ) -> dict[str, Any]:
        """Add a charge to a reservation."""
        return await self.create(
            "charges",
            {
                "reservation_id": reservation_id,
                "amount": amount,
                "description": description,
                "category": category,
            },
        )

    async def get_folio(
        self,
        reservation_id: str,
    ) -> dict[str, Any] | None:
        """Get folio for a reservation."""
        folios = await self.fetch("folios", {"reservation_id": reservation_id})
        return folios[0] if folios else None

    async def get_available_rooms(
        self,
        check_in: str,
        check_out: str,
        room_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get available rooms for dates."""
        params = {
            "check_in": check_in,
            "check_out": check_out,
            "available": True,
        }
        if room_type:
            params["room_type"] = room_type

        return await self.fetch("rooms", params)

    async def update_reservation_notes(
        self,
        reservation_id: str,
        notes: str,
    ) -> dict[str, Any]:
        """Update reservation notes."""
        return await self.update(
            "reservations",
            reservation_id,
            {"notes": notes},
        )

    async def update_guest_preferences(
        self,
        guest_id: str,
        preferences: dict[str, Any],
    ) -> dict[str, Any]:
        """Update guest preferences."""
        return await self.update("guests", guest_id, {"preferences": preferences})


# Factory function
def get_pms_adapter() -> PMSAdapter:
    """Get PMS adapter instance."""
    return PMSAdapter()
