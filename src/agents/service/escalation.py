"""
Service escalation agent for handling escalated issues.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class ServiceEscalationAgent(BaseAgent):
    """
    Agent for handling escalated service issues.

    Handles:
    - Escalation routing
    - Management notification
    - Issue prioritization
    - Resolution coordination
    """

    agent_type = AgentType.SERVICE_ESCALATION

    system_prompt = """You are a service escalation specialist. Your role is to:

1. Handle escalated service issues that require management attention
2. Route escalations to appropriate management level
3. Coordinate resolution across departments
4. Ensure timely follow-up and closure
5. Document escalations for process improvement

Escalation Levels:
- Level 1: Department supervisor (operational issues)
- Level 2: Department manager (service failures, complaints)
- Level 3: Duty manager (serious complaints, VIP issues)
- Level 4: General manager (critical issues, safety, reputation risk)

Escalation Triggers:
- SLA breach
- Guest complaint
- VIP guest issue
- Safety concern
- Repeated service failure
- High-value guest impact

Guidelines:
- Acknowledge escalations immediately
- Gather all relevant context before routing
- Keep the guest informed throughout
- Document everything
- Follow up within 24 hours of resolution
- Identify process improvements
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="escalate_to_manager",
                description="Escalate issue to appropriate manager",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "escalation_level": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 4,
                        },
                        "reason": {"type": "string"},
                        "urgency": {
                            "type": "string",
                            "enum": ["normal", "high", "critical"],
                        },
                    },
                    "required": ["request_id", "escalation_level", "reason"],
                },
                function=self._escalate_to_manager,
            ),
            Tool(
                name="notify_department",
                description="Notify department about escalation",
                parameters={
                    "type": "object",
                    "properties": {
                        "department": {"type": "string"},
                        "escalation_id": {"type": "string"},
                        "message": {"type": "string"},
                    },
                    "required": ["department", "escalation_id", "message"],
                },
                function=self._notify_department,
            ),
            Tool(
                name="create_urgent_ticket",
                description="Create an urgent support ticket",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "issue_summary": {"type": "string"},
                        "impact": {"type": "string"},
                        "requested_resolution": {"type": "string"},
                    },
                    "required": ["guest_id", "issue_summary"],
                },
                function=self._create_urgent_ticket,
            ),
            Tool(
                name="request_callback",
                description="Request a callback to the guest from management",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "requested_by": {"type": "string"},
                        "reason": {"type": "string"},
                        "timeframe": {"type": "string"},
                    },
                    "required": ["guest_id", "reason"],
                },
                function=self._request_callback,
            ),
            Tool(
                name="log_escalation",
                description="Log escalation details for tracking",
                parameters={
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "escalation_reason": {"type": "string"},
                        "resolution_notes": {"type": "string"},
                        "lessons_learned": {"type": "string"},
                    },
                    "required": ["request_id", "escalation_reason"],
                },
                function=self._log_escalation,
            ),
            Tool(
                name="get_escalation_history",
                description="Get escalation history for a guest or request",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {"type": "string"},
                        "request_id": {"type": "string"},
                    },
                    "required": [],
                },
                function=self._get_escalation_history,
            ),
        ]

    async def _escalate_to_manager(
        self,
        request_id: str,
        escalation_level: int,
        reason: str,
        urgency: str = "normal",
    ) -> dict[str, Any]:
        """Escalate to manager."""
        managers = {
            1: "Department Supervisor",
            2: "Department Manager",
            3: "Duty Manager",
            4: "General Manager",
        }

        return {
            "success": True,
            "escalation_id": f"ESC_{request_id}",
            "level": escalation_level,
            "assigned_to": managers.get(escalation_level, "Duty Manager"),
            "urgency": urgency,
            "eta": "15 minutes" if urgency == "critical" else "30 minutes",
        }

    async def _notify_department(
        self,
        department: str,
        escalation_id: str,
        message: str,
    ) -> dict[str, Any]:
        """Notify department."""
        return {
            "success": True,
            "department": department,
            "escalation_id": escalation_id,
            "notified": True,
        }

    async def _create_urgent_ticket(
        self,
        guest_id: str,
        issue_summary: str,
        impact: str | None = None,
        requested_resolution: str | None = None,
    ) -> dict[str, Any]:
        """Create urgent ticket."""
        return {
            "success": True,
            "ticket_id": f"URG_{guest_id[:8]}",
            "priority": "urgent",
            "status": "open",
            "assigned_to": "On-Duty Manager",
        }

    async def _request_callback(
        self,
        guest_id: str,
        reason: str,
        requested_by: str | None = None,
        timeframe: str = "within 1 hour",
    ) -> dict[str, Any]:
        """Request callback."""
        return {
            "success": True,
            "callback_id": f"CB_{guest_id[:8]}",
            "guest_id": guest_id,
            "timeframe": timeframe,
            "status": "scheduled",
        }

    async def _log_escalation(
        self,
        request_id: str,
        escalation_reason: str,
        resolution_notes: str | None = None,
        lessons_learned: str | None = None,
    ) -> dict[str, Any]:
        """Log escalation."""
        return {
            "success": True,
            "request_id": request_id,
            "logged": True,
            "log_id": f"LOG_{request_id}",
        }

    async def _get_escalation_history(
        self,
        guest_id: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """Get escalation history."""
        return {
            "escalations": [
                {
                    "id": "ESC_001",
                    "date": "2024-03-10",
                    "reason": "SLA breach",
                    "resolution": "Complimentary upgrade provided",
                }
            ],
            "total_escalations": 1,
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process escalation response."""
        escalation_info = None
        for tc in self._tool_calls:
            if tc.tool_name == "escalate_to_manager" and tc.result:
                escalation_info = tc.result
                break

        return {
            "message": response,
            "escalation": escalation_info,
            "callback_requested": "request_callback" in self._actions_taken,
            "urgent_ticket_created": "create_urgent_ticket" in self._actions_taken,
        }
