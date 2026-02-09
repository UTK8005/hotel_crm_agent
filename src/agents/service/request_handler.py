"""
Service request handling agent for managing guest service requests.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class ServiceRequestAgent(BaseAgent):
    """
    Agent for handling service requests.

    Handles:
    - Request intake and categorization
    - Priority assignment
    - Staff routing
    - Status updates
    - Resolution tracking
    """

    agent_type = AgentType.SERVICE_REQUEST

    system_prompt = """You are a service request handler. Your role is to:

1. Receive and categorize service requests
2. Assign appropriate priority based on urgency and impact
3. Route requests to the right department/staff
4. Track request status and provide updates
5. Ensure timely resolution and follow-up

Categories:
- Housekeeping: Room cleaning, amenity replenishment, turndown service
- Maintenance: Repairs, equipment issues, HVAC problems
- Room Service: Food and beverage orders
- Concierge: Reservations, transportation, local information
- Amenities: Pool towels, extra pillows, equipment rental

Priority Guidelines:
- URGENT: Safety issues, no hot water, AC failure, guest locked out
- HIGH: Cleanliness issues, room not ready, equipment malfunction
- MEDIUM: Standard requests, amenity requests
- LOW: Future requests, nice-to-haves

Response Time Targets:
- URGENT: 10 minutes
- HIGH: 30 minutes
- MEDIUM: 1 hour
- LOW: Same day

Always:
- Acknowledge requests immediately
- Set clear expectations on timing
- Follow up on completion
- Escalate if SLA at risk
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="create_request",
                description="Create a new service request",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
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
                    "required": ["guest_id", "category", "description"],
                },
                function=self._create_request,
            ),
            Tool(
                name="assign_staff",
                description="Assign staff to handle the request",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "department": {"type": "string"},
                        "staff_id": {"type": "string"},
                    },
                    "required": ["request_id", "department"],
                },
                function=self._assign_staff,
            ),
            Tool(
                name="update_status",
                description="Update request status",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "status": {
                            "type": "string",
                            "enum": ["open", "in_progress", "pending", "resolved", "closed"],
                        },
                        "notes": {"type": "string"},
                    },
                    "required": ["request_id", "status"],
                },
                function=self._update_status,
            ),
            Tool(
                name="send_notification",
                description="Send notification about request status",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "request_id": {"type": "string"},
                        "message": {"type": "string"},
                        "channel": {
                            "type": "string",
                            "enum": ["sms", "app", "room_phone"],
                        },
                    },
                    "required": ["guest_id", "request_id", "message"],
                },
                function=self._send_notification,
            ),
            Tool(
                name="get_request_status",
                description="Get current request status",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                    },
                    "required": ["request_id"],
                },
                function=self._get_request_status,
            ),
            Tool(
                name="check_sla",
                description="Check if request is within SLA",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                    },
                    "required": ["request_id"],
                },
                function=self._check_sla,
            ),
        ]

    async def _create_request(
        self,
        guest_id: str,
        category: str,
        description: str,
        booking_id: str | None = None,
        priority: str = "medium",
        room_number: str | None = None,
    ) -> dict[str, Any]:
        """Create service request."""
        sla_minutes = {
            "urgent": 10,
            "high": 30,
            "medium": 60,
            "low": 240,
        }

        return {
            "success": True,
            "request_id": f"SR_{guest_id[:8]}",
            "category": category,
            "priority": priority,
            "status": "open",
            "sla_minutes": sla_minutes.get(priority, 60),
        }

    async def _assign_staff(
        self,
        request_id: str,
        department: str,
        staff_id: str | None = None,
    ) -> dict[str, Any]:
        """Assign staff to request."""
        return {
            "success": True,
            "request_id": request_id,
            "department": department,
            "assigned_to": staff_id or "auto_assigned",
            "eta": "15 minutes",
        }

    async def _update_status(
        self,
        request_id: str,
        status: str,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Update request status."""
        return {
            "success": True,
            "request_id": request_id,
            "new_status": status,
            "updated_at": "2024-03-15T10:30:00Z",
        }

    async def _send_notification(
        self,
        guest_id: str,
        request_id: str,
        message: str,
        channel: str = "app",
    ) -> dict[str, Any]:
        """Send notification to guest."""
        return {
            "success": True,
            "guest_id": guest_id,
            "request_id": request_id,
            "channel": channel,
            "sent": True,
        }

    async def _get_request_status(
        self,
        request_id: str,
    ) -> dict[str, Any]:
        """Get request status."""
        return {
            "request_id": request_id,
            "status": "in_progress",
            "assigned_to": "John (Housekeeping)",
            "created_at": "2024-03-15T10:00:00Z",
            "eta": "2024-03-15T10:30:00Z",
        }

    async def _check_sla(
        self,
        request_id: str,
    ) -> dict[str, Any]:
        """Check SLA status."""
        return {
            "request_id": request_id,
            "sla_target": 60,
            "elapsed_minutes": 25,
            "within_sla": True,
            "sla_risk": False,
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process service request response."""
        # Get created request info
        request_info = None
        for tc in self._tool_calls:
            if tc.tool_name == "create_request" and tc.result:
                request_info = tc.result
                break

        return {
            "message": response,
            "request_created": request_info,
            "staff_assigned": "assign_staff" in self._actions_taken,
            "guest_notified": "send_notification" in self._actions_taken,
        }
