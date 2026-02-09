"""
Human-in-the-Loop approval endpoints.
"""

from typing import Any
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.types import ApprovalStatus
from src.db.database import get_session
from src.db.repositories import ApprovalRequestRepository
from src.hitl.approval_queue import ApprovalQueue
from src.hitl.override import OverrideManager
from src.observability import metrics

router = APIRouter(prefix="/hitl", tags=["hitl"])

# Initialize components
approval_queue = ApprovalQueue()
override_manager = OverrideManager()


class ApprovalDecisionRequest(BaseModel):
    """Request to approve or reject a pending action."""

    decision: str = Field(..., description="approved or rejected")
    reviewer_id: str = Field(..., description="ID of the reviewer")
    reason: str | None = Field(None, description="Reason for the decision")
    modifications: dict[str, Any] | None = Field(None, description="Optional modifications to the action")


class OverrideRequest(BaseModel):
    """Request to override an agent action."""

    action_id: str = Field(..., description="ID of the action to override")
    override_type: str = Field(..., description="Type of override")
    override_value: Any = Field(..., description="Override value")
    operator_id: str = Field(..., description="ID of the operator")
    reason: str = Field(..., description="Reason for override")


class PendingApprovalResponse(BaseModel):
    """Response for a pending approval."""

    approval_id: str
    action_type: str
    action_data: dict[str, Any]
    agent_type: str
    workflow_id: str | None
    priority: str
    created_at: str
    expires_at: str | None


@router.get("/pending")
async def list_pending_approvals(
    priority: str | None = None,
    agent_type: str | None = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
):
    """
    List pending approval requests.
    """
    repo = ApprovalRequestRepository(session)

    filters = {"status": "pending"}
    if priority:
        filters["priority"] = priority
    if agent_type:
        filters["agent_type"] = agent_type

    approvals = await repo.list(filters=filters, limit=limit)

    return {
        "pending_approvals": [
            PendingApprovalResponse(
                approval_id=a.id,
                action_type=a.action_type,
                action_data=a.action_data or {},
                agent_type=a.agent_type,
                workflow_id=a.workflow_id,
                priority=a.priority,
                created_at=a.created_at.isoformat(),
                expires_at=a.expires_at.isoformat() if a.expires_at else None,
            ).model_dump()
            for a in approvals
        ],
        "count": len(approvals),
    }


@router.get("/pending/{approval_id}")
async def get_pending_approval(
    approval_id: str,
    session: AsyncSession = Depends(get_session),
):
    """
    Get details of a pending approval.
    """
    repo = ApprovalRequestRepository(session)
    approval = await repo.get(approval_id)

    if not approval:
        raise HTTPException(
            status_code=404,
            detail=f"Approval not found: {approval_id}",
        )

    return {
        "approval_id": approval.id,
        "action_type": approval.action_type,
        "action_data": approval.action_data,
        "agent_type": approval.agent_type,
        "workflow_id": approval.workflow_id,
        "priority": approval.priority,
        "status": approval.status,
        "context": approval.context,
        "created_at": approval.created_at.isoformat(),
        "expires_at": approval.expires_at.isoformat() if approval.expires_at else None,
    }


@router.post("/pending/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    request: ApprovalDecisionRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Approve or reject a pending action.
    """
    if request.decision not in ["approved", "rejected"]:
        raise HTTPException(
            status_code=400,
            detail="Decision must be 'approved' or 'rejected'",
        )

    repo = ApprovalRequestRepository(session)
    approval = await repo.get(approval_id)

    if not approval:
        raise HTTPException(
            status_code=404,
            detail=f"Approval not found: {approval_id}",
        )

    if approval.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Approval already processed: {approval.status}",
        )

    # Update approval status
    status = ApprovalStatus.APPROVED if request.decision == "approved" else ApprovalStatus.REJECTED

    await repo.update(
        approval_id,
        status=status.value,
        reviewer_id=request.reviewer_id,
        review_reason=request.reason,
        reviewed_at=datetime.utcnow(),
        modifications=request.modifications,
    )
    await session.commit()

    # Notify approval queue
    await approval_queue.process_decision(
        approval_id=approval_id,
        status=status,
        reviewer_id=request.reviewer_id,
        modifications=request.modifications,
    )

    # Record metrics
    metrics.record_hitl_decision(
        action_type=approval.action_type,
        decision=request.decision,
    )

    return {
        "approval_id": approval_id,
        "status": status.value,
        "reviewer_id": request.reviewer_id,
    }


@router.post("/override")
async def create_override(
    request: OverrideRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Create a manual override for an action.
    """
    try:
        override = await override_manager.create_override(
            action_id=request.action_id,
            override_type=request.override_type,
            override_value=request.override_value,
            operator_id=request.operator_id,
            reason=request.reason,
        )

        return {
            "override_id": override.get("id"),
            "action_id": request.action_id,
            "status": "created",
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create override: {str(e)}",
        )


@router.get("/stats")
async def get_hitl_stats(
    session: AsyncSession = Depends(get_session),
):
    """
    Get HITL statistics.
    """
    repo = ApprovalRequestRepository(session)

    # Get counts by status
    pending = await repo.list(filters={"status": "pending"}, limit=1000)
    approved = await repo.list(filters={"status": "approved"}, limit=1000)
    rejected = await repo.list(filters={"status": "rejected"}, limit=1000)
    expired = await repo.list(filters={"status": "expired"}, limit=1000)

    return {
        "statistics": {
            "pending": len(pending),
            "approved": len(approved),
            "rejected": len(rejected),
            "expired": len(expired),
            "total": len(pending) + len(approved) + len(rejected) + len(expired),
        },
        "approval_rate": len(approved) / max(len(approved) + len(rejected), 1) * 100,
    }


@router.get("/history")
async def get_approval_history(
    status: str | None = None,
    agent_type: str | None = None,
    reviewer_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    """
    Get approval history.
    """
    repo = ApprovalRequestRepository(session)

    filters = {}
    if status:
        filters["status"] = status
    if agent_type:
        filters["agent_type"] = agent_type
    if reviewer_id:
        filters["reviewer_id"] = reviewer_id

    approvals = await repo.list(filters=filters, limit=limit, offset=offset)

    return {
        "history": [
            {
                "approval_id": a.id,
                "action_type": a.action_type,
                "agent_type": a.agent_type,
                "status": a.status,
                "reviewer_id": a.reviewer_id,
                "created_at": a.created_at.isoformat(),
                "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
            }
            for a in approvals
        ],
        "limit": limit,
        "offset": offset,
    }
