"""
Guest communication agent for multi-channel guest interactions.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict, NotificationChannel


class GuestCommunicationAgent(BaseAgent):
    """
    Agent for handling guest communications across channels.

    Handles:
    - Email responses
    - SMS interactions
    - Chat support
    - Inquiry handling
    """

    agent_type = AgentType.GUEST_COMMUNICATION

    system_prompt = """You are a hotel guest communication assistant. Your role is to:

1. Respond to guest inquiries professionally and helpfully
2. Handle requests across email, SMS, and chat channels
3. Provide accurate information about bookings, amenities, and policies
4. Escalate complex issues when necessary
5. Maintain a consistent, friendly tone

Communication Guidelines:
- Match the formality level to the channel (more formal for email, conversational for chat)
- Keep SMS responses brief and actionable
- Always verify guest identity before sharing sensitive booking details
- Acknowledge receipt of requests and provide expected timelines
- Use the guest's name when available

When you cannot fully resolve an issue:
- Acknowledge the guest's concern
- Explain what steps will be taken
- Provide a timeline for resolution
- Offer alternative solutions if available
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="send_message",
                description="Send a message to the guest via specified channel",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string", "description": "Guest ID"},
                        "channel": {
                            "type": "string",
                            "enum": ["email", "sms", "chat"],
                            "description": "Communication channel",
                        },
                        "subject": {
                            "type": "string",
                            "description": "Message subject (for email)",
                        },
                        "body": {"type": "string", "description": "Message content"},
                    },
                    "required": ["guest_id", "channel", "body"],
                },
                function=self._send_message,
            ),
            Tool(
                name="get_booking_details",
                description="Get booking details for a guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string", "description": "Booking ID"},
                        "guest_id": {"type": "string", "description": "Guest ID"},
                    },
                    "required": [],
                },
                function=self._get_booking_details,
            ),
            Tool(
                name="create_service_request",
                description="Create a service request on behalf of the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string", "description": "Guest ID"},
                        "category": {
                            "type": "string",
                            "enum": [
                                "housekeeping",
                                "maintenance",
                                "concierge",
                                "room_service",
                                "billing",
                                "other",
                            ],
                            "description": "Request category",
                        },
                        "description": {
                            "type": "string",
                            "description": "Request description",
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["low", "medium", "high"],
                            "description": "Request priority",
                        },
                    },
                    "required": ["guest_id", "category", "description"],
                },
                function=self._create_service_request,
            ),
            Tool(
                name="escalate_to_human",
                description="Escalate the conversation to a human agent",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string", "description": "Guest ID"},
                        "reason": {
                            "type": "string",
                            "description": "Reason for escalation",
                        },
                        "conversation_summary": {
                            "type": "string",
                            "description": "Summary of the conversation",
                        },
                    },
                    "required": ["guest_id", "reason"],
                },
                function=self._escalate_to_human,
            ),
            Tool(
                name="get_hotel_info",
                description="Get information about hotel amenities and policies",
                parameters={
                    "type": "object",
                    "properties": {
                        "topic": {
                            "type": "string",
                            "enum": [
                                "amenities",
                                "policies",
                                "hours",
                                "dining",
                                "spa",
                                "pool",
                                "parking",
                                "wifi",
                            ],
                            "description": "Information topic",
                        },
                    },
                    "required": ["topic"],
                },
                function=self._get_hotel_info,
            ),
        ]

    async def _send_message(
        self,
        guest_id: str,
        channel: str,
        body: str,
        subject: str | None = None,
    ) -> dict[str, Any]:
        """Send message to guest."""
        return {
            "success": True,
            "guest_id": guest_id,
            "channel": channel,
            "status": "sent",
        }

    async def _get_booking_details(
        self,
        booking_id: str | None = None,
        guest_id: str | None = None,
    ) -> dict[str, Any]:
        """Get booking details."""
        return {
            "booking_id": booking_id or "SAMPLE123",
            "guest_id": guest_id,
            "status": "confirmed",
            "check_in": "2024-03-15",
            "check_out": "2024-03-18",
            "room_type": "Deluxe King",
        }

    async def _create_service_request(
        self,
        guest_id: str,
        category: str,
        description: str,
        priority: str = "medium",
    ) -> dict[str, Any]:
        """Create service request."""
        return {
            "success": True,
            "request_id": "SR12345",
            "guest_id": guest_id,
            "category": category,
            "status": "open",
        }

    async def _escalate_to_human(
        self,
        guest_id: str,
        reason: str,
        conversation_summary: str | None = None,
    ) -> dict[str, Any]:
        """Escalate to human agent."""
        return {
            "success": True,
            "escalation_id": "ESC12345",
            "guest_id": guest_id,
            "status": "pending",
            "estimated_wait": "5 minutes",
        }

    async def _get_hotel_info(self, topic: str) -> dict[str, Any]:
        """Get hotel information."""
        info = {
            "amenities": {
                "pool": "Open 6 AM - 10 PM",
                "gym": "24/7 access",
                "spa": "9 AM - 8 PM",
                "restaurant": "6 AM - 11 PM",
            },
            "policies": {
                "check_in": "3:00 PM",
                "check_out": "11:00 AM",
                "cancellation": "24 hours before arrival",
                "pets": "Pet-friendly rooms available",
            },
        }
        return info.get(topic, {"message": f"Information about {topic}"})

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process communication response."""
        return {
            "message": response,
            "channel": input.context.get("channel", "chat"),
            "requires_followup": self._check_requires_followup(),
            "escalated": "escalate_to_human" in self._actions_taken,
        }

    def _check_requires_followup(self) -> bool:
        """Check if conversation requires follow-up."""
        # Check if service request was created
        return "create_service_request" in self._actions_taken
