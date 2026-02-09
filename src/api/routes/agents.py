"""
Agent execution endpoints.
"""

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.registry import AgentRegistry
from src.core.types import AgentType, AgentInput
from src.db.database import get_session
from src.observability import metrics

router = APIRouter(prefix="/agents", tags=["agents"])

# Initialize agent registry
agent_registry = AgentRegistry()


class AgentExecutionRequest(BaseModel):
    """Request to execute an agent."""

    agent_type: str = Field(..., description="Type of agent to execute")
    message: str = Field(..., description="User message to process")
    context: dict[str, Any] = Field(default_factory=dict, description="Additional context")
    guest_id: str | None = Field(None, description="Guest ID if applicable")
    booking_id: str | None = Field(None, description="Booking ID if applicable")
    conversation_id: str | None = Field(None, description="Existing conversation ID")


class AgentExecutionResponse(BaseModel):
    """Response from agent execution."""

    execution_id: str
    agent_type: str
    response: str
    tool_calls: list[dict[str, Any]]
    requires_approval: bool
    metadata: dict[str, Any]


@router.get("/types")
async def list_agent_types():
    """List available agent types."""
    return {
        "agent_types": [
            {
                "type": agent_type.value,
                "description": _get_agent_description(agent_type),
            }
            for agent_type in AgentType
        ]
    }


@router.post("/execute", response_model=AgentExecutionResponse)
async def execute_agent(
    request: AgentExecutionRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    """
    Execute an agent with the given message.
    """
    # Validate agent type
    try:
        agent_type = AgentType(request.agent_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid agent type: {request.agent_type}",
        )

    # Get or create agent
    try:
        agent = agent_registry.get_agent(agent_type)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to initialize agent: {str(e)}",
        )

    # Create input
    execution_id = str(uuid4())
    agent_input = AgentInput(
        workflow_id=request.conversation_id or str(uuid4()),
        agent_type=agent_type,
        context={
            "guest_id": request.guest_id,
            "booking_id": request.booking_id,
            **request.context,
        },
    )

    # Execute agent
    try:
        output = await agent.execute(agent_input, user_message=request.message)

        # Record metrics
        metrics.record_agent_execution(
            agent_type=agent_type.value,
            success=True,
            duration_seconds=0.0,  # Would be calculated from actual execution
        )

        return AgentExecutionResponse(
            execution_id=execution_id,
            agent_type=agent_type.value,
            response=output.response,
            tool_calls=[
                {"name": tc.tool_name, "arguments": tc.arguments, "result": tc.result}
                for tc in output.tool_calls
            ],
            requires_approval=output.requires_approval,
            metadata=output.metadata,
        )

    except Exception as e:
        metrics.record_agent_execution(
            agent_type=agent_type.value,
            success=False,
            duration_seconds=0.0,
        )
        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {str(e)}",
        )


@router.post("/chat/{conversation_id}")
async def chat_with_agent(
    conversation_id: str,
    request: AgentExecutionRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Continue a conversation with an agent.
    """
    # Override conversation ID
    request.conversation_id = conversation_id

    # Validate agent type
    try:
        agent_type = AgentType(request.agent_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid agent type: {request.agent_type}",
        )

    agent = agent_registry.get_agent(agent_type)

    agent_input = AgentInput(
        workflow_id=conversation_id,
        agent_type=agent_type,
        context={
            "guest_id": request.guest_id,
            "booking_id": request.booking_id,
            **request.context,
        },
    )

    try:
        output = await agent.execute(agent_input, user_message=request.message)
        return {
            "conversation_id": conversation_id,
            "response": output.response,
            "tool_calls": [
                {"name": tc.tool_name, "arguments": tc.arguments}
                for tc in output.tool_calls
            ],
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Chat failed: {str(e)}",
        )


def _get_agent_description(agent_type: AgentType) -> str:
    """Get description for agent type."""
    descriptions = {
        AgentType.GUEST_ONBOARDING: "Handles guest welcome and preference collection",
        AgentType.GUEST_COMMUNICATION: "Multi-channel guest communication",
        AgentType.PRE_STAY: "Pre-arrival confirmations and upsells",
        AgentType.IN_STAY: "In-stay service requests and support",
        AgentType.POST_STAY: "Post-checkout feedback and loyalty",
        AgentType.LEAD_QUALIFICATION: "Qualify and score leads",
        AgentType.LEAD_FOLLOWUP: "Automated lead follow-ups",
        AgentType.SERVICE_REQUEST: "Handle service requests",
        AgentType.SERVICE_ESCALATION: "Escalate complex issues",
    }
    return descriptions.get(agent_type, "No description available")
