"""
Workflow management endpoints.
"""

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.types import WorkflowContext
from src.db.database import get_session
from src.db.repositories import WorkflowExecutionRepository
from src.workflows.booking_lifecycle import BookingLifecycleWorkflow
from src.workflows.lead_management import LeadManagementWorkflow
from src.workflows.service_request import ServiceRequestWorkflow
from src.observability import metrics

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowStartRequest(BaseModel):
    """Request to start a workflow."""

    workflow_type: str = Field(..., description="Type of workflow")
    context: dict[str, Any] = Field(default_factory=dict, description="Workflow context")
    guest_id: str | None = None
    booking_id: str | None = None
    lead_id: str | None = None
    service_request_id: str | None = None


class WorkflowStatusResponse(BaseModel):
    """Workflow status response."""

    workflow_id: str
    workflow_type: str
    status: str
    current_node: str | None
    context: dict[str, Any]
    created_at: str
    updated_at: str


WORKFLOW_TYPES = {
    "booking_lifecycle": BookingLifecycleWorkflow,
    "lead_management": LeadManagementWorkflow,
    "service_request": ServiceRequestWorkflow,
}


@router.get("/types")
async def list_workflow_types():
    """List available workflow types."""
    return {
        "workflow_types": [
            {
                "type": wf_type,
                "description": _get_workflow_description(wf_type),
            }
            for wf_type in WORKFLOW_TYPES.keys()
        ]
    }


@router.post("/start")
async def start_workflow(
    request: WorkflowStartRequest,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    """
    Start a new workflow.
    """
    if request.workflow_type not in WORKFLOW_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid workflow type: {request.workflow_type}",
        )

    workflow_id = str(uuid4())
    workflow_class = WORKFLOW_TYPES[request.workflow_type]
    workflow = workflow_class()

    # Create initial context
    context = WorkflowContext(
        workflow_id=workflow_id,
        workflow_type=request.workflow_type,
        current_agent=None,
        data={
            "guest_id": request.guest_id,
            "booking_id": request.booking_id,
            "lead_id": request.lead_id,
            "service_request_id": request.service_request_id,
            **request.context,
        },
    )

    # Store workflow execution
    repo = WorkflowExecutionRepository(session)
    await repo.create(
        workflow_id=workflow_id,
        workflow_type=request.workflow_type,
        status="pending",
        context=context.model_dump(),
    )
    await session.commit()

    # Start workflow in background
    background_tasks.add_task(
        _run_workflow,
        workflow,
        context,
        session,
    )

    return {
        "workflow_id": workflow_id,
        "workflow_type": request.workflow_type,
        "status": "started",
    }


@router.get("/{workflow_id}", response_model=WorkflowStatusResponse)
async def get_workflow_status(
    workflow_id: str,
    session: AsyncSession = Depends(get_session),
):
    """
    Get workflow status.
    """
    repo = WorkflowExecutionRepository(session)
    execution = await repo.get(workflow_id)

    if not execution:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow not found: {workflow_id}",
        )

    return WorkflowStatusResponse(
        workflow_id=execution.id,
        workflow_type=execution.workflow_type,
        status=execution.status,
        current_node=execution.current_node,
        context=execution.context or {},
        created_at=execution.created_at.isoformat(),
        updated_at=execution.updated_at.isoformat(),
    )


@router.post("/{workflow_id}/resume")
async def resume_workflow(
    workflow_id: str,
    input_data: dict[str, Any] = None,
    background_tasks: BackgroundTasks = None,
    session: AsyncSession = Depends(get_session),
):
    """
    Resume a paused workflow with optional input.
    """
    repo = WorkflowExecutionRepository(session)
    execution = await repo.get(workflow_id)

    if not execution:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow not found: {workflow_id}",
        )

    if execution.status not in ["paused", "pending_approval"]:
        raise HTTPException(
            status_code=400,
            detail=f"Workflow cannot be resumed from status: {execution.status}",
        )

    # Update status
    await repo.update(workflow_id, status="running")
    await session.commit()

    return {
        "workflow_id": workflow_id,
        "status": "resumed",
    }


@router.post("/{workflow_id}/cancel")
async def cancel_workflow(
    workflow_id: str,
    session: AsyncSession = Depends(get_session),
):
    """
    Cancel a running workflow.
    """
    repo = WorkflowExecutionRepository(session)
    execution = await repo.get(workflow_id)

    if not execution:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow not found: {workflow_id}",
        )

    if execution.status in ["completed", "cancelled", "failed"]:
        raise HTTPException(
            status_code=400,
            detail=f"Workflow already in terminal state: {execution.status}",
        )

    await repo.update(workflow_id, status="cancelled")
    await session.commit()

    return {
        "workflow_id": workflow_id,
        "status": "cancelled",
    }


@router.get("")
async def list_workflows(
    status: str | None = None,
    workflow_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    """
    List workflows with optional filters.
    """
    repo = WorkflowExecutionRepository(session)

    filters = {}
    if status:
        filters["status"] = status
    if workflow_type:
        filters["workflow_type"] = workflow_type

    executions = await repo.list(filters=filters, limit=limit, offset=offset)

    return {
        "workflows": [
            {
                "workflow_id": e.id,
                "workflow_type": e.workflow_type,
                "status": e.status,
                "current_node": e.current_node,
                "created_at": e.created_at.isoformat(),
            }
            for e in executions
        ],
        "limit": limit,
        "offset": offset,
    }


async def _run_workflow(
    workflow,
    context: WorkflowContext,
    session: AsyncSession,
):
    """Run workflow in background."""
    repo = WorkflowExecutionRepository(session)

    try:
        await repo.update(context.workflow_id, status="running")
        await session.commit()

        # Build and run workflow graph
        graph = workflow.build()

        initial_state = {
            "context": context,
            "messages": [],
            "current_stage": "start",
            "requires_hitl": False,
        }

        result = await graph.ainvoke(initial_state)

        await repo.update(
            context.workflow_id,
            status="completed",
            context=result.get("context", {}).model_dump() if hasattr(result.get("context"), "model_dump") else result.get("context", {}),
        )
        await session.commit()

        metrics.record_workflow_execution(
            workflow_type=context.workflow_type,
            status="completed",
        )

    except Exception as e:
        await repo.update(
            context.workflow_id,
            status="failed",
            error=str(e),
        )
        await session.commit()

        metrics.record_workflow_execution(
            workflow_type=context.workflow_type,
            status="failed",
        )


def _get_workflow_description(workflow_type: str) -> str:
    """Get description for workflow type."""
    descriptions = {
        "booking_lifecycle": "Complete booking journey from pre-stay to post-stay",
        "lead_management": "Lead qualification and follow-up automation",
        "service_request": "Service request handling and escalation",
    }
    return descriptions.get(workflow_type, "No description available")
