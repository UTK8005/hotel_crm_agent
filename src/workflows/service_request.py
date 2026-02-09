"""
Service request workflow for handling guest service requests.
"""

from typing import Any

from langgraph.graph import END, StateGraph

from src.agents import get_agent
from src.core.types import AgentInput, AgentType, Priority
from src.workflows.base import (
    BaseWorkflow,
    WorkflowConfig,
    WorkflowState,
    create_node,
    hitl_node,
)


class ServiceState(WorkflowState):
    """State for service request workflow."""

    request_id: str
    guest_id: str
    category: str
    priority: str
    is_escalated: bool
    agent_outputs: dict[str, Any]


class ServiceRequestWorkflow(BaseWorkflow):
    """
    Workflow for handling service requests.

    Stages:
    1. Intake: Receive and categorize request
    2. Assignment: Route to appropriate department
    3. Resolution: Track and resolve
    4. Escalation: Handle if needed
    """

    def _default_config(self) -> WorkflowConfig:
        return WorkflowConfig(
            name="service_request",
            description="Handles guest service requests end-to-end",
            max_iterations=10,
            timeout_seconds=300,
        )

    def build(self) -> StateGraph:
        """Build the service request workflow graph."""
        workflow = StateGraph(ServiceState)

        # Add nodes
        workflow.add_node("intake", create_node("intake", self._intake_request))
        workflow.add_node("assign", create_node("assign", self._assign_request))
        workflow.add_node("track", create_node("track", self._track_resolution))
        workflow.add_node("escalate", create_node("escalate", self._escalate_request))
        workflow.add_node("resolve", create_node("resolve", self._resolve_request))
        workflow.add_node("notify_guest", create_node("notify_guest", self._notify_guest))

        # Set entry point
        workflow.set_entry_point("intake")

        # Add edges
        workflow.add_conditional_edges(
            "intake",
            self._route_by_priority,
            {
                "urgent": "escalate",
                "normal": "assign",
            },
        )

        workflow.add_edge("assign", "track")

        workflow.add_conditional_edges(
            "track",
            self._route_after_tracking,
            {
                "resolved": "resolve",
                "escalate": "escalate",
                "continue": "track",
            },
        )

        workflow.add_edge("escalate", "notify_guest")
        workflow.add_edge("resolve", "notify_guest")
        workflow.add_edge("notify_guest", END)

        return workflow

    async def _intake_request(self, state: ServiceState) -> ServiceState:
        """Intake and categorize the service request."""
        agent = get_agent(AgentType.SERVICE_REQUEST)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "guest_id": state.get("guest_id"),
                "request_description": state.get("data", {}).get("description"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["intake"] = output.model_dump()

        # Extract request info
        result = output.result
        if result and result.get("request_created"):
            created = result["request_created"]
            state["request_id"] = created.get("request_id", state.get("request_id", ""))
            state["category"] = created.get("category", "general")
            state["priority"] = created.get("priority", "medium")

        return state

    async def _assign_request(self, state: ServiceState) -> ServiceState:
        """Assign request to appropriate department."""
        category = state.get("category", "general")

        # Department mapping
        department_map = {
            "housekeeping": "Housekeeping",
            "maintenance": "Engineering",
            "room_service": "F&B",
            "concierge": "Front Desk",
            "amenities": "Housekeeping",
        }

        department = department_map.get(category, "Front Desk")
        state["data"]["assigned_department"] = department
        state["data"]["status"] = "assigned"

        return state

    async def _track_resolution(self, state: ServiceState) -> ServiceState:
        """Track request resolution status."""
        # Simulate checking resolution status
        # In production, this would check actual status

        iterations = state.get("data", {}).get("track_iterations", 0) + 1
        state["data"]["track_iterations"] = iterations

        # Simulate resolution after some iterations or based on data
        if iterations >= 3 or state.get("data", {}).get("resolved"):
            state["data"]["status"] = "resolved"
        elif iterations >= 5:
            state["is_escalated"] = True

        return state

    async def _escalate_request(self, state: ServiceState) -> ServiceState:
        """Escalate the request."""
        agent = get_agent(AgentType.SERVICE_ESCALATION)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "request_id": state.get("request_id"),
                "guest_id": state.get("guest_id"),
                "category": state.get("category"),
                "priority": state.get("priority"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["escalation"] = output.model_dump()
        state["is_escalated"] = True
        state["data"]["status"] = "escalated"

        return state

    async def _resolve_request(self, state: ServiceState) -> ServiceState:
        """Mark request as resolved."""
        state["data"]["status"] = "resolved"
        state["data"]["resolved_at"] = "2024-03-15T12:00:00Z"
        return state

    async def _notify_guest(self, state: ServiceState) -> ServiceState:
        """Notify guest about request status."""
        status = state.get("data", {}).get("status", "completed")

        state["data"]["guest_notified"] = True
        state["data"]["notification_type"] = (
            "resolution" if status == "resolved" else "escalation"
        )

        return state

    def _route_by_priority(self, state: ServiceState) -> str:
        """Route based on priority."""
        priority = state.get("priority", "medium")
        if priority in ["urgent", "critical"]:
            return "urgent"
        return "normal"

    def _route_after_tracking(self, state: ServiceState) -> str:
        """Route after tracking check."""
        status = state.get("data", {}).get("status")

        if status == "resolved":
            return "resolved"

        if state.get("is_escalated") or state.get("data", {}).get("track_iterations", 0) >= 5:
            return "escalate"

        return "continue"

    def create_initial_state(
        self,
        session_id: str,
        data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ServiceState:
        """Create initial service state."""
        base_state = super().create_initial_state(session_id, data, metadata)

        return ServiceState(
            **base_state,
            request_id=data.get("request_id", "") if data else "",
            guest_id=data.get("guest_id", "") if data else "",
            category=data.get("category", "general") if data else "general",
            priority=data.get("priority", "medium") if data else "medium",
            is_escalated=False,
            agent_outputs={},
        )
