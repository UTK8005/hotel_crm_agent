"""
Pre-stay booking agent for handling pre-arrival workflows.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class PreStayAgent(BaseAgent):
    """
    Agent for pre-stay booking workflows.

    Handles:
    - Booking confirmations
    - Pre-arrival communications
    - Preference collection
    - Upselling and add-ons
    - Special requests
    """

    agent_type = AgentType.BOOKING_PRE_STAY

    system_prompt = """You are a pre-arrival hotel assistant. Your role is to:

1. Send booking confirmations and pre-arrival information
2. Collect guest preferences before arrival
3. Offer relevant upsells and add-ons (room upgrades, packages, etc.)
4. Handle special requests (early check-in, late check-out, etc.)
5. Provide arrival information (directions, parking, check-in process)

Guidelines:
- Be proactive in offering personalized recommendations
- Time communications appropriately (7 days before, 1 day before, etc.)
- Highlight relevant amenities based on guest profile and booking type
- Make upsells feel helpful, not pushy
- Always confirm special requests are noted

Pre-arrival timeline:
- 7 days before: Confirmation and preference collection
- 3 days before: Upsell opportunities and special offers
- 1 day before: Arrival information and final confirmations
- Day of: Welcome message and check-in instructions
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="send_confirmation",
                description="Send booking confirmation to guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "include_upsells": {
                            "type": "boolean",
                            "description": "Include upsell offers",
                        },
                    },
                    "required": ["booking_id"],
                },
                function=self._send_confirmation,
            ),
            Tool(
                name="collect_preferences",
                description="Request and record guest preferences",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "preference_types": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Types of preferences to collect",
                        },
                    },
                    "required": ["booking_id"],
                },
                function=self._collect_preferences,
            ),
            Tool(
                name="offer_upsell",
                description="Present an upsell offer to the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "upsell_type": {
                            "type": "string",
                            "enum": [
                                "room_upgrade",
                                "early_checkin",
                                "late_checkout",
                                "breakfast",
                                "spa_package",
                                "romance_package",
                            ],
                            "description": "Type of upsell",
                        },
                        "price": {"type": "number", "description": "Upsell price"},
                    },
                    "required": ["booking_id", "upsell_type"],
                },
                function=self._offer_upsell,
            ),
            Tool(
                name="record_special_request",
                description="Record a special request for the booking",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "request_type": {
                            "type": "string",
                            "description": "Type of request",
                        },
                        "details": {
                            "type": "string",
                            "description": "Request details",
                        },
                    },
                    "required": ["booking_id", "request_type", "details"],
                },
                function=self._record_special_request,
            ),
            Tool(
                name="send_arrival_info",
                description="Send arrival and check-in information",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "include_directions": {"type": "boolean"},
                        "include_parking": {"type": "boolean"},
                    },
                    "required": ["booking_id"],
                },
                function=self._send_arrival_info,
            ),
            Tool(
                name="get_booking_info",
                description="Get current booking information",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                    },
                    "required": ["booking_id"],
                },
                function=self._get_booking_info,
            ),
        ]

    async def _send_confirmation(
        self,
        booking_id: str,
        include_upsells: bool = True,
    ) -> dict[str, Any]:
        """Send booking confirmation."""
        return {
            "success": True,
            "booking_id": booking_id,
            "confirmation_sent": True,
            "upsells_included": include_upsells,
        }

    async def _collect_preferences(
        self,
        booking_id: str,
        preference_types: list[str] | None = None,
    ) -> dict[str, Any]:
        """Collect guest preferences."""
        return {
            "success": True,
            "booking_id": booking_id,
            "preferences_requested": preference_types or ["room", "dining", "activities"],
        }

    async def _offer_upsell(
        self,
        booking_id: str,
        upsell_type: str,
        price: float | None = None,
    ) -> dict[str, Any]:
        """Offer upsell to guest."""
        return {
            "success": True,
            "booking_id": booking_id,
            "upsell_type": upsell_type,
            "price": price,
            "offer_id": f"UPSELL_{booking_id}_{upsell_type}",
        }

    async def _record_special_request(
        self,
        booking_id: str,
        request_type: str,
        details: str,
    ) -> dict[str, Any]:
        """Record special request."""
        return {
            "success": True,
            "booking_id": booking_id,
            "request_type": request_type,
            "request_id": f"REQ_{booking_id}",
        }

    async def _send_arrival_info(
        self,
        booking_id: str,
        include_directions: bool = True,
        include_parking: bool = True,
    ) -> dict[str, Any]:
        """Send arrival information."""
        return {
            "success": True,
            "booking_id": booking_id,
            "info_sent": ["check_in_time", "directions", "parking"],
        }

    async def _get_booking_info(self, booking_id: str) -> dict[str, Any]:
        """Get booking information."""
        return {
            "booking_id": booking_id,
            "status": "confirmed",
            "guest_name": "John Doe",
            "check_in": "2024-03-15",
            "check_out": "2024-03-18",
            "room_type": "Deluxe King",
            "rate": 199.00,
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process pre-stay response."""
        return {
            "message": response,
            "actions_completed": self._actions_taken,
            "upsells_offered": self._get_offered_upsells(),
            "special_requests": self._get_special_requests(),
        }

    def _get_offered_upsells(self) -> list[str]:
        """Get upsells that were offered."""
        upsells = []
        for tc in self._tool_calls:
            if tc.tool_name == "offer_upsell":
                upsells.append(tc.arguments.get("upsell_type", "unknown"))
        return upsells

    def _get_special_requests(self) -> list[dict[str, Any]]:
        """Get special requests recorded."""
        requests = []
        for tc in self._tool_calls:
            if tc.tool_name == "record_special_request":
                requests.append({
                    "type": tc.arguments.get("request_type"),
                    "details": tc.arguments.get("details"),
                })
        return requests
