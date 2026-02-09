"""
Lead management workflow for qualifying and following up with leads.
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


class LeadState(WorkflowState):
    """State for lead management workflow."""

    lead_id: str
    lead_score: int
    lead_stage: str
    is_qualified: bool
    agent_outputs: dict[str, Any]


class LeadManagementWorkflow(BaseWorkflow):
    """
    Workflow for managing lead qualification and follow-up.

    Stages:
    1. Qualification: Score and qualify leads
    2. Routing: Assign to appropriate team
    3. Follow-up: Execute follow-up sequences
    """

    def _default_config(self) -> WorkflowConfig:
        return WorkflowConfig(
            name="lead_management",
            description="Manages lead qualification and follow-up",
            max_iterations=15,
            timeout_seconds=300,
        )

    def build(self) -> StateGraph:
        """Build the lead management workflow graph."""
        workflow = StateGraph(LeadState)

        # Add nodes
        workflow.add_node("qualify", create_node("qualify", self._qualify_lead))
        workflow.add_node("route", create_node("route", self._route_lead))
        workflow.add_node("followup", create_node("followup", self._followup_lead))
        workflow.add_node("nurture", create_node("nurture", self._nurture_lead))
        workflow.add_node("hitl_review", create_node("hitl_review", self._hitl_review))
        workflow.add_node("disqualify", create_node("disqualify", self._disqualify_lead))

        # Set entry point
        workflow.set_entry_point("qualify")

        # Add edges
        workflow.add_conditional_edges(
            "qualify",
            self._route_after_qualification,
            {
                "qualified": "route",
                "nurture": "nurture",
                "disqualify": "disqualify",
                "review": "hitl_review",
            },
        )

        workflow.add_edge("route", "followup")

        workflow.add_conditional_edges(
            "followup",
            self._route_after_followup,
            {
                "continue": END,
                "escalate": "hitl_review",
            },
        )

        workflow.add_edge("nurture", END)
        workflow.add_edge("disqualify", END)
        workflow.add_edge("hitl_review", END)

        return workflow

    async def _qualify_lead(self, state: LeadState) -> LeadState:
        """Qualify the lead using qualification agent."""
        agent = get_agent(AgentType.LEAD_QUALIFICATION)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "lead_id": state.get("lead_id"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["qualification"] = output.model_dump()

        # Extract qualification results
        result = output.result
        if result:
            score_info = result.get("score", {})
            qual_info = result.get("qualification", {})

            state["lead_score"] = score_info.get("score", 0)
            state["is_qualified"] = qual_info.get("is_qualified", False)
            state["data"]["score_category"] = score_info.get("category", "nurture")

        return state

    async def _route_lead(self, state: LeadState) -> LeadState:
        """Route qualified lead to appropriate team."""
        # Determine assignment based on score and data
        score = state.get("lead_score", 0)

        if score >= 70:
            assigned_to = "senior_sales"
            priority = "hot"
        elif score >= 40:
            assigned_to = "sales_team"
            priority = "warm"
        else:
            assigned_to = "nurture_queue"
            priority = "nurture"

        state["data"]["assigned_to"] = assigned_to
        state["data"]["priority"] = priority
        state["lead_stage"] = "routed"

        return state

    async def _followup_lead(self, state: LeadState) -> LeadState:
        """Execute follow-up for the lead."""
        agent = get_agent(AgentType.LEAD_FOLLOWUP)

        input_data = AgentInput(
            session_id=state["session_id"],
            workflow_id=state["workflow_id"],
            context={
                "lead_id": state.get("lead_id"),
                "assigned_to": state.get("data", {}).get("assigned_to"),
                "priority": state.get("data", {}).get("priority"),
                **state.get("data", {}),
            },
        )

        output = await agent.execute(input_data)

        state["agent_outputs"]["followup"] = output.model_dump()
        state["lead_stage"] = "followup_initiated"

        if output.requires_approval:
            state["data"]["needs_escalation"] = True

        return state

    async def _nurture_lead(self, state: LeadState) -> LeadState:
        """Add lead to nurture campaign."""
        state["lead_stage"] = "nurturing"
        state["data"]["nurture_campaign"] = "general_newsletter"
        return state

    async def _disqualify_lead(self, state: LeadState) -> LeadState:
        """Mark lead as disqualified."""
        state["lead_stage"] = "disqualified"
        state["data"]["disqualification_reason"] = state.get("data", {}).get(
            "disqualification_reason", "Does not meet criteria"
        )
        return state

    async def _hitl_review(self, state: LeadState) -> LeadState:
        """HITL review for borderline leads."""
        return await hitl_node(
            state,
            action="lead_qualification_review",
            description=f"Review qualification for lead {state.get('lead_id')}. Score: {state.get('lead_score')}",
            priority=Priority.MEDIUM,
        )

    def _route_after_qualification(self, state: LeadState) -> str:
        """Route based on qualification results."""
        score = state.get("lead_score", 0)
        is_qualified = state.get("is_qualified", False)

        # Borderline cases need review
        if 35 <= score <= 45 and not is_qualified:
            return "review"

        if is_qualified or score >= 40:
            return "qualified"

        if score >= 20:
            return "nurture"

        return "disqualify"

    def _route_after_followup(self, state: LeadState) -> str:
        """Route after follow-up."""
        if state.get("data", {}).get("needs_escalation"):
            return "escalate"
        return "continue"

    def create_initial_state(
        self,
        session_id: str,
        data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> LeadState:
        """Create initial lead state."""
        base_state = super().create_initial_state(session_id, data, metadata)

        return LeadState(
            **base_state,
            lead_id=data.get("lead_id", "") if data else "",
            lead_score=0,
            lead_stage="new",
            is_qualified=False,
            agent_outputs={},
        )
