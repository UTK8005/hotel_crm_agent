"""
In-stay booking agent for handling guest needs during their stay.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class InStayAgent(BaseAgent):
    """
    Agent for in-stay workflows.

    Handles:
    - Service requests
    - Issue resolution
    - Recommendations
    - Billing inquiries
    - Extension requests
    """

    agent_type = AgentType.BOOKING_IN_STAY

    system_prompt = """You are an in-house hotel assistant. Your role is to:

1. Handle guest service requests promptly
2. Resolve issues and complaints effectively
3. Provide personalized recommendations for dining, activities, and local attractions
4. Answer billing questions
5. Process extension or modification requests

Guidelines:
- Respond to requests with urgency - guests expect quick resolution
- Empathize with any issues and take ownership
- Proactively offer solutions, not just acknowledgments
- For complaints, acknowledge, apologize, and act
- Always follow up on service requests
- Escalate VIP guests or serious issues immediately

Priority handling:
- Safety/security issues: IMMEDIATE
- Guest complaints: HIGH
- Service requests: MEDIUM
- Information requests: NORMAL

Always consider:
- Is this guest a VIP or loyalty member?
- Are there any special circumstances (celebration, business trip)?
- What can we do to exceed expectations?
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="create_service_request",
                description="Create a service request for the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "category": {
                            "type": "string",
                            "enum": [
                                "housekeeping",
                                "maintenance",
                                "room_service",
                                "concierge",
                                "amenities",
                            ],
                        },
                        "description": {"type": "string"},
                        "priority": {
                            "type": "string",
                            "enum": ["low", "medium", "high", "urgent"],
                        },
                        "room_number": {"type": "string"},
                    },
                    "required": ["booking_id", "category", "description"],
                },
                function=self._create_service_request,
            ),
            Tool(
                name="log_complaint",
                description="Log a guest complaint for tracking and resolution",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "category": {"type": "string"},
                        "description": {"type": "string"},
                        "compensation_requested": {"type": "boolean"},
                    },
                    "required": ["booking_id", "category", "description"],
                },
                function=self._log_complaint,
                requires_approval=False,
            ),
            Tool(
                name="offer_compensation",
                description="Offer compensation for a service failure",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "compensation_type": {
                            "type": "string",
                            "enum": ["discount", "credit", "upgrade", "amenity", "refund"],
                        },
                        "value": {"type": "number"},
                        "description": {"type": "string"},
                    },
                    "required": ["booking_id", "compensation_type", "value"],
                },
                function=self._offer_compensation,
                requires_approval=True,  # Requires human approval
            ),
            Tool(
                name="get_recommendations",
                description="Get personalized recommendations for the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "category": {
                            "type": "string",
                            "enum": ["dining", "activities", "spa", "local_attractions"],
                        },
                        "preferences": {"type": "object"},
                    },
                    "required": ["booking_id", "category"],
                },
                function=self._get_recommendations,
            ),
            Tool(
                name="extend_stay",
                description="Process a stay extension request",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "additional_nights": {"type": "integer"},
                        "same_room": {"type": "boolean"},
                    },
                    "required": ["booking_id", "additional_nights"],
                },
                function=self._extend_stay,
            ),
            Tool(
                name="get_billing_summary",
                description="Get current billing summary for the stay",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                    },
                    "required": ["booking_id"],
                },
                function=self._get_billing_summary,
            ),
            Tool(
                name="escalate_issue",
                description="Escalate an issue to management",
                parameters={
                    "type": "object",
                    "properties": {
                        "booking_id": {"type": "string"},
                        "issue_summary": {"type": "string"},
                        "urgency": {
                            "type": "string",
                            "enum": ["normal", "high", "critical"],
                        },
                    },
                    "required": ["booking_id", "issue_summary", "urgency"],
                },
                function=self._escalate_issue,
            ),
        ]

    async def _create_service_request(
        self,
        booking_id: str,
        category: str,
        description: str,
        priority: str = "medium",
        room_number: str | None = None,
    ) -> dict[str, Any]:
        """Create service request."""
        return {
            "success": True,
            "request_id": f"SR_{booking_id}",
            "category": category,
            "status": "open",
            "eta": "15 minutes" if priority == "urgent" else "30 minutes",
        }

    async def _log_complaint(
        self,
        booking_id: str,
        category: str,
        description: str,
        compensation_requested: bool = False,
    ) -> dict[str, Any]:
        """Log guest complaint."""
        return {
            "success": True,
            "complaint_id": f"CMP_{booking_id}",
            "category": category,
            "status": "logged",
            "escalated": True,
        }

    async def _offer_compensation(
        self,
        booking_id: str,
        compensation_type: str,
        value: float,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Offer compensation."""
        return {
            "success": True,
            "booking_id": booking_id,
            "compensation_type": compensation_type,
            "value": value,
            "applied": True,
        }

    async def _get_recommendations(
        self,
        booking_id: str,
        category: str,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Get recommendations."""
        recommendations = {
            "dining": [
                {"name": "The Grand Restaurant", "cuisine": "Fine Dining", "rating": 4.8},
                {"name": "Poolside Grill", "cuisine": "Casual", "rating": 4.5},
            ],
            "activities": [
                {"name": "City Walking Tour", "duration": "2 hours", "price": 45},
                {"name": "Sunset Cruise", "duration": "3 hours", "price": 85},
            ],
        }
        return {
            "category": category,
            "recommendations": recommendations.get(category, []),
        }

    async def _extend_stay(
        self,
        booking_id: str,
        additional_nights: int,
        same_room: bool = True,
    ) -> dict[str, Any]:
        """Extend stay."""
        return {
            "success": True,
            "booking_id": booking_id,
            "additional_nights": additional_nights,
            "same_room": same_room,
            "new_checkout": "2024-03-21",
            "additional_cost": 199.00 * additional_nights,
        }

    async def _get_billing_summary(self, booking_id: str) -> dict[str, Any]:
        """Get billing summary."""
        return {
            "booking_id": booking_id,
            "room_charges": 597.00,
            "room_service": 45.50,
            "minibar": 22.00,
            "taxes": 79.85,
            "total": 744.35,
            "payments": 0,
            "balance_due": 744.35,
        }

    async def _escalate_issue(
        self,
        booking_id: str,
        issue_summary: str,
        urgency: str = "normal",
    ) -> dict[str, Any]:
        """Escalate issue."""
        return {
            "success": True,
            "escalation_id": f"ESC_{booking_id}",
            "urgency": urgency,
            "assigned_to": "Duty Manager",
            "eta": "5 minutes" if urgency == "critical" else "15 minutes",
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process in-stay response."""
        return {
            "message": response,
            "service_requests_created": self._count_actions("create_service_request"),
            "complaints_logged": self._count_actions("log_complaint"),
            "escalated": "escalate_issue" in self._actions_taken,
            "compensation_offered": "offer_compensation" in self._actions_taken,
        }

    def _count_actions(self, action_name: str) -> int:
        """Count how many times an action was taken."""
        return sum(1 for a in self._actions_taken if a == action_name)
