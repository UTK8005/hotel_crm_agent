"""
Booking lifecycle workflow for managing the guest journey.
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


class BookingState(WorkflowState):
    """State for booking lifecycle workflow."""

    booking_id: str
    guest_id: str
    booking_stage: str  # pre_stay, in_stay, post_stay
    agent_outputs: dict[str, Any]


class BookingLifecycleWorkflow(BaseWorkflow):
    """
    Workflow for managing the complete booking lifecycle.

    Stages:
    1. Pre-stay: Confirmation, preferences, upsells
    2. In-stay: Service handling, issue resolution
    3. Post-stay: Feedback, reviews, loyalty
    """

    def _default_config(self) -> WorkflowConfig:
        return WorkflowConfig(
            name="booking_lifecycle",
            description="Manages guest journey from booking to post-stay",
            max_iterations=20,
            timeout_seconds=600,
        )

    def build(self) -> StateGraph:
        """Build the booking lifecycle workflow graph."""
        workflow = StateGraph(BookingState)

        # Add nodes
        workflow.add_node("determine_stage", create_node("determine_stage", self._determine_stage))
        workflow.add_node("pre_stay", create_node("pre_stay", self._pre_stay_handler))
        workflow.add_node("in_stay", create_node("in_stay", self._in_stay_handler))
        workflow.add_node("post_stay", create_node("post_stay", self._post_stay_handler))
        workflow.add_node("hitl_review", create_node("hitl_review", self._hitl_review))
        workflow.add_node("error_handler", create_node("error_handler", self._error_handler))

        # Set entry point
        workflow.set_entry_point("determine_stage")

        # Add edges
        workflow.add_conditional_edges(
            "determine_stage",
            self._route_by_stage,
            {
                "pre_stay": "pre_stay",
                "in_stay": "in_stay",
                "post_stay": "post_stay",
                "error": "error_handler",
            },
        )

        workflow.add_conditional_edges(
            "pre_stay",
            self._route_after_agent,
            {
                "continue": END,
                "escalate": "hitl_review",
                "error": "error_handler",
            },
        )

        workflow.add_conditional_edges(
            "in_stay",
            self._route_after_agent,
            {
                "continue": END,
                "escalate": "hitl_review",
                "error": "error_handler",
            },
        )

        workflow.add_conditional_edges(
            "post_stay",
            self._route_after_agent,
            {
                "continue": END,
                "escalate": "hitl_review",
                "error": "error_handler",
            },
        )

        workflow.add_edge("hitl_review", END)
        workflow.add_edge("error_handler", END)

        return workflow

    async def _determine_stage(self, state: BookingState) -> BookingState:
        """Determine the current booking stage."""
        # Get booking stage from data or determine based on dates
        stage = state.get("data", {}).get("stage")

        if not stage:
            # Determine based on booking status
            booking_status = state.get("data", {}).get("booking_status", "confirmed")
            if booking_status == "confirmed":
                stage = "pre_stay"
            elif booking_status == "checked_in":
                stage = "in_stay"
            elif booking_status in ["checked_out", "completed"]:
                stage = "post_stay"
            else:
                stage = "pre_stay"

        state["booking_stage"] = stage
        state["agent_outputs"] = state.get("agent_outputs", {})

        return state

    async def _pre_stay_handler(self, state: BookingState) -> BookingState:
        """Handle pre-stay stage with PreStayAgent."""
        agent = get_agent(AgentType.BOOKING_PRE_STAY)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "booking_id": state.get("booking_id"),
                "guest_id": state.get("guest_id"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["pre_stay"] = output.model_dump()
        state["data"]["pre_stay_complete"] = output.success

        if output.requires_approval:
            state["data"]["needs_escalation"] = True
            state["data"]["escalation_reason"] = output.approval_reason

        return state

    async def _in_stay_handler(self, state: BookingState) -> BookingState:
        """Handle in-stay stage with InStayAgent."""
        agent = get_agent(AgentType.BOOKING_IN_STAY)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "booking_id": state.get("booking_id"),
                "guest_id": state.get("guest_id"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["in_stay"] = output.model_dump()
        state["data"]["in_stay_complete"] = output.success

        if output.requires_approval:
            state["data"]["needs_escalation"] = True
            state["data"]["escalation_reason"] = output.approval_reason

        return state

    async def _post_stay_handler(self, state: BookingState) -> BookingState:
        """Handle post-stay stage with PostStayAgent."""
        agent = get_agent(AgentType.BOOKING_POST_STAY)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "booking_id": state.get("booking_id"),
                "guest_id": state.get("guest_id"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["post_stay"] = output.model_dump()
        state["data"]["post_stay_complete"] = output.success

        return state

    async def _hitl_review(self, state: BookingState) -> BookingState:
        """HITL review node."""
        reason = state.get("data", {}).get("escalation_reason", "Agent escalation")

        return await hitl_node(
            state,
            action=f"booking_{state.get('booking_stage')}_review",
            description=f"Review required for booking {state.get('booking_id')}: {reason}",
            priority=Priority.HIGH,
        )

    async def _error_handler(self, state: BookingState) -> BookingState:
        """Handle workflow errors."""
        state["status"] = "failed"
        return state

    def _route_by_stage(self, state: BookingState) -> str:
        """Route to appropriate stage handler."""
        if state.get("errors"):
            return "error"

        stage = state.get("booking_stage", "pre_stay")
        return stage

    def _route_after_agent(self, state: BookingState) -> str:
        """Route after agent execution."""
        if state.get("errors"):
            return "error"

        if state.get("data", {}).get("needs_escalation"):
            return "escalate"

        return "continue"

    def create_initial_state(
        self,
        session_id: str,
        data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> BookingState:
        """Create initial booking state."""
        base_state = super().create_initial_state(session_id, data, metadata)

        return BookingState(
            **base_state,
            booking_id=data.get("booking_id", "") if data else "",
            guest_id=data.get("guest_id", "") if data else "",
            booking_stage="pre_stay",
            agent_outputs={},
        )
