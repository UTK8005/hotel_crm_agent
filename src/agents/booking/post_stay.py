"""
Post-stay booking agent for handling post-departure workflows.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class PostStayAgent(BaseAgent):
    """
    Agent for post-stay workflows.

    Handles:
    - Thank you messages
    - Feedback collection
    - Review requests
    - Loyalty program updates
    - Future booking incentives
    """

    agent_type = AgentType.BOOKING_POST_STAY

    system_prompt = """You are a post-stay hotel assistant. Your role is to:

1. Send personalized thank you messages after checkout
2. Collect feedback on the guest's experience
3. Request reviews on appropriate platforms
4. Update loyalty program points and status
5. Offer incentives for future bookings

Guidelines:
- Personalize messages based on the guest's stay
- Be sensitive to any issues that occurred during the stay
- Don't request reviews if there were unresolved complaints
- Time communications appropriately (1 day after, 7 days after)
- Make loyalty benefits clear and valuable

Post-stay timeline:
- Day of checkout: Thank you message
- 1 day after: Feedback survey
- 3 days after: Review request (if feedback positive)
- 7 days after: Future booking offer / loyalty update

For guests with issues:
- Acknowledge the issues sincerely
- Confirm any promised follow-ups or compensations
- Offer direct contact for feedback rather than public reviews
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="send_thank_you",
                description="Send a thank you message to the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "personalization": {
                            "type": "object",
                            "description": "Personalization elements",
                        },
                    },
                    "required": ["booking_id"],
                },
                function=self._send_thank_you,
            ),
            Tool(
                name="send_survey",
                description="Send a feedback survey to the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "survey_type": {
                            "type": "string",
                            "enum": ["short", "detailed", "nps"],
                        },
                    },
                    "required": ["booking_id"],
                },
                function=self._send_survey,
            ),
            Tool(
                name="request_review",
                description="Request a review on specified platform",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "platform": {
                            "type": "string",
                            "enum": ["google", "tripadvisor", "booking.com", "internal"],
                        },
                    },
                    "required": ["booking_id", "platform"],
                },
                function=self._request_review,
            ),
            Tool(
                name="update_loyalty_points",
                description="Update guest loyalty points for the stay",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "booking_id": {"type": "string"},
                        "points_earned": {"type": "integer"},
                        "bonus_points": {"type": "integer"},
                    },
                    "required": ["guest_id", "booking_id", "points_earned"],
                },
                function=self._update_loyalty_points,
            ),
            Tool(
                name="send_future_offer",
                description="Send an offer for future bookings",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "offer_type": {
                            "type": "string",
                            "enum": ["discount", "upgrade", "package", "points_bonus"],
                        },
                        "value": {"type": "string"},
                        "valid_until": {"type": "string"},
                    },
                    "required": ["guest_id", "offer_type", "value"],
                },
                function=self._send_future_offer,
            ),
            Tool(
                name="get_stay_summary",
                description="Get a summary of the guest's stay",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                    },
                    "required": ["booking_id"],
                },
                function=self._get_stay_summary,
            ),
            Tool(
                name="check_issues",
                description="Check if there were any issues during the stay",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                    },
                    "required": ["booking_id"],
                },
                function=self._check_issues,
            ),
        ]

    async def _send_thank_you(
        self,
        booking_id: str,
        personalization: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send thank you message."""
        return {
            "success": True,
            "booking_id": booking_id,
            "message_type": "thank_you",
            "sent": True,
        }

    async def _send_survey(
        self,
        booking_id: str,
        survey_type: str = "short",
    ) -> dict[str, Any]:
        """Send feedback survey."""
        return {
            "success": True,
            "booking_id": booking_id,
            "survey_type": survey_type,
            "survey_url": f"https://survey.hotel.com/{booking_id}",
        }

    async def _request_review(
        self,
        booking_id: str,
        platform: str,
    ) -> dict[str, Any]:
        """Request review."""
        return {
            "success": True,
            "booking_id": booking_id,
            "platform": platform,
            "review_link": f"https://{platform}.com/review/{booking_id}",
        }

    async def _update_loyalty_points(
        self,
        guest_id: str,
        booking_id: str,
        points_earned: int,
        bonus_points: int = 0,
    ) -> dict[str, Any]:
        """Update loyalty points."""
        total_points = points_earned + bonus_points
        return {
            "success": True,
            "guest_id": guest_id,
            "points_earned": points_earned,
            "bonus_points": bonus_points,
            "total_points": total_points,
            "new_balance": 1500 + total_points,  # Mock balance
        }

    async def _send_future_offer(
        self,
        guest_id: str,
        offer_type: str,
        value: str,
        valid_until: str | None = None,
    ) -> dict[str, Any]:
        """Send future booking offer."""
        return {
            "success": True,
            "guest_id": guest_id,
            "offer_type": offer_type,
            "value": value,
            "offer_code": f"RETURN{guest_id[:6].upper()}",
        }

    async def _get_stay_summary(self, booking_id: str) -> dict[str, Any]:
        """Get stay summary."""
        return {
            "booking_id": booking_id,
            "guest_name": "John Doe",
            "check_in": "2024-03-15",
            "check_out": "2024-03-18",
            "nights": 3,
            "room_type": "Deluxe King",
            "total_spent": 744.35,
            "services_used": ["restaurant", "spa", "room_service"],
        }

    async def _check_issues(self, booking_id: str) -> dict[str, Any]:
        """Check for issues during stay."""
        return {
            "booking_id": booking_id,
            "had_issues": False,
            "complaints": [],
            "unresolved_issues": [],
            "compensations_given": [],
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process post-stay response."""
        return {
            "message": response,
            "thank_you_sent": "send_thank_you" in self._actions_taken,
            "survey_sent": "send_survey" in self._actions_taken,
            "review_requested": "request_review" in self._actions_taken,
            "loyalty_updated": "update_loyalty_points" in self._actions_taken,
            "offer_sent": "send_future_offer" in self._actions_taken,
        }
