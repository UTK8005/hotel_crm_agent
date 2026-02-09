"""
Approval queue management for HITL workflows.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

import structlog

from src.core.config import settings
from src.core.constants import DEFAULT_APPROVAL_TIMEOUT_SECONDS
from src.core.exceptions import (
    ApprovalDeniedError,
    ApprovalRequiredError,
    ApprovalTimeoutError,
)
from src.core.types import ApprovalStatus, Priority

logger = structlog.get_logger(__name__)


class PendingApproval:
    """Represents a pending approval request."""

    def __init__(
        self,
        action: str,
        description: str,
        context: dict[str, Any],
        requester_agent: str,
        workflow_id: str | None = None,
        priority: Priority = Priority.MEDIUM,
        timeout_seconds: int = DEFAULT_APPROVAL_TIMEOUT_SECONDS,
    ):
        self.id = str(uuid4())
        self.action = action
        self.description = description
        self.context = context
        self.requester_agent = requester_agent
        self.workflow_id = workflow_id
        self.priority = priority
        self.status = ApprovalStatus.PENDING
        self.created_at = datetime.utcnow()
        self.expires_at = self.created_at + timedelta(seconds=timeout_seconds)
        self.responded_at: datetime | None = None
        self.responded_by: str | None = None
        self.response_comments: str | None = None

        # Event for async waiting
        self._event = asyncio.Event()

    @property
    def is_expired(self) -> bool:
        """Check if the approval request has expired."""
        return datetime.utcnow() > self.expires_at

    @property
    def is_pending(self) -> bool:
        """Check if the approval is still pending."""
        return self.status == ApprovalStatus.PENDING and not self.is_expired

    def approve(
        self,
        responded_by: str,
        comments: str | None = None,
    ) -> None:
        """Approve the request."""
        self.status = ApprovalStatus.APPROVED
        self.responded_at = datetime.utcnow()
        self.responded_by = responded_by
        self.response_comments = comments
        self._event.set()

        logger.info(
            "Approval granted",
            approval_id=self.id,
            action=self.action,
            responded_by=responded_by,
        )

    def deny(
        self,
        responded_by: str,
        comments: str | None = None,
    ) -> None:
        """Deny the request."""
        self.status = ApprovalStatus.DENIED
        self.responded_at = datetime.utcnow()
        self.responded_by = responded_by
        self.response_comments = comments
        self._event.set()

        logger.info(
            "Approval denied",
            approval_id=self.id,
            action=self.action,
            responded_by=responded_by,
        )

    def expire(self) -> None:
        """Mark the request as expired."""
        self.status = ApprovalStatus.EXPIRED
        self._event.set()

        logger.warning(
            "Approval expired",
            approval_id=self.id,
            action=self.action,
        )

    def cancel(self) -> None:
        """Cancel the request."""
        self.status = ApprovalStatus.CANCELLED
        self._event.set()

        logger.info(
            "Approval cancelled",
            approval_id=self.id,
            action=self.action,
        )

    async def wait(self, timeout: float | None = None) -> ApprovalStatus:
        """
        Wait for the approval to be resolved.

        Args:
            timeout: Optional timeout in seconds

        Returns:
            Final approval status
        """
        if timeout is None:
            # Use remaining time until expiration
            remaining = (self.expires_at - datetime.utcnow()).total_seconds()
            timeout = max(0, remaining)

        try:
            await asyncio.wait_for(self._event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            self.expire()

        return self.status

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "id": self.id,
            "action": self.action,
            "description": self.description,
            "context": self.context,
            "requester_agent": self.requester_agent,
            "workflow_id": self.workflow_id,
            "priority": self.priority.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
            "responded_by": self.responded_by,
            "response_comments": self.response_comments,
        }


class ApprovalQueue:
    """
    Manages pending approval requests.
    """

    def __init__(self):
        self._pending: dict[str, PendingApproval] = {}
        self._history: list[PendingApproval] = []
        self._max_history = 1000

    async def request_approval(
        self,
        action: str,
        description: str,
        context: dict[str, Any],
        requester_agent: str,
        workflow_id: str | None = None,
        priority: Priority = Priority.MEDIUM,
        timeout_seconds: int = DEFAULT_APPROVAL_TIMEOUT_SECONDS,
        wait: bool = True,
    ) -> PendingApproval:
        """
        Create a new approval request.

        Args:
            action: Action requiring approval
            description: Description of the action
            context: Context data for the approver
            requester_agent: Agent requesting approval
            workflow_id: Optional associated workflow
            priority: Request priority
            timeout_seconds: Timeout for the request
            wait: Whether to wait for resolution

        Returns:
            PendingApproval object

        Raises:
            ApprovalTimeoutError: If request times out
            ApprovalDeniedError: If request is denied
        """
        approval = PendingApproval(
            action=action,
            description=description,
            context=context,
            requester_agent=requester_agent,
            workflow_id=workflow_id,
            priority=priority,
            timeout_seconds=timeout_seconds,
        )

        self._pending[approval.id] = approval

        logger.info(
            "Approval requested",
            approval_id=approval.id,
            action=action,
            priority=priority.value,
            workflow_id=workflow_id,
        )

        if wait:
            status = await approval.wait()
            self._move_to_history(approval.id)

            if status == ApprovalStatus.APPROVED:
                return approval
            elif status == ApprovalStatus.DENIED:
                raise ApprovalDeniedError(
                    approval.id,
                    approval.response_comments,
                )
            elif status == ApprovalStatus.EXPIRED:
                raise ApprovalTimeoutError(approval.id)
            else:
                raise ApprovalRequiredError(
                    action,
                    "Approval was cancelled",
                    approval.id,
                )

        return approval

    def get_pending(
        self,
        priority: Priority | None = None,
        workflow_id: str | None = None,
    ) -> list[PendingApproval]:
        """
        Get pending approval requests.

        Args:
            priority: Filter by priority
            workflow_id: Filter by workflow

        Returns:
            List of pending approvals
        """
        # Clean up expired
        self._cleanup_expired()

        pending = [a for a in self._pending.values() if a.is_pending]

        if priority:
            pending = [a for a in pending if a.priority == priority]

        if workflow_id:
            pending = [a for a in pending if a.workflow_id == workflow_id]

        # Sort by priority and creation time
        priority_order = {
            Priority.CRITICAL: 0,
            Priority.HIGH: 1,
            Priority.MEDIUM: 2,
            Priority.LOW: 3,
        }
        pending.sort(
            key=lambda a: (priority_order.get(a.priority, 99), a.created_at)
        )

        return pending

    def get_by_id(self, approval_id: str) -> PendingApproval | None:
        """Get approval by ID."""
        return self._pending.get(approval_id)

    def approve(
        self,
        approval_id: str,
        responded_by: str,
        comments: str | None = None,
    ) -> PendingApproval:
        """
        Approve a pending request.

        Args:
            approval_id: Approval ID
            responded_by: Who approved
            comments: Optional comments

        Returns:
            Updated PendingApproval

        Raises:
            KeyError: If approval not found
        """
        approval = self._pending.get(approval_id)
        if not approval:
            raise KeyError(f"Approval not found: {approval_id}")

        approval.approve(responded_by, comments)
        self._move_to_history(approval_id)
        return approval

    def deny(
        self,
        approval_id: str,
        responded_by: str,
        comments: str | None = None,
    ) -> PendingApproval:
        """
        Deny a pending request.

        Args:
            approval_id: Approval ID
            responded_by: Who denied
            comments: Optional comments

        Returns:
            Updated PendingApproval

        Raises:
            KeyError: If approval not found
        """
        approval = self._pending.get(approval_id)
        if not approval:
            raise KeyError(f"Approval not found: {approval_id}")

        approval.deny(responded_by, comments)
        self._move_to_history(approval_id)
        return approval

    def cancel(self, approval_id: str) -> PendingApproval:
        """
        Cancel a pending request.

        Args:
            approval_id: Approval ID

        Returns:
            Updated PendingApproval
        """
        approval = self._pending.get(approval_id)
        if not approval:
            raise KeyError(f"Approval not found: {approval_id}")

        approval.cancel()
        self._move_to_history(approval_id)
        return approval

    def get_history(
        self,
        limit: int = 100,
        status: ApprovalStatus | None = None,
    ) -> list[PendingApproval]:
        """Get historical approvals."""
        history = self._history[-limit:]

        if status:
            history = [a for a in history if a.status == status]

        return history

    def _cleanup_expired(self) -> None:
        """Clean up expired requests."""
        expired_ids = [
            aid for aid, a in self._pending.items()
            if a.is_expired and a.status == ApprovalStatus.PENDING
        ]

        for aid in expired_ids:
            approval = self._pending[aid]
            approval.expire()
            self._move_to_history(aid)

    def _move_to_history(self, approval_id: str) -> None:
        """Move approval to history."""
        if approval_id in self._pending:
            approval = self._pending.pop(approval_id)
            self._history.append(approval)

            # Trim history if too long
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]

    def get_stats(self) -> dict[str, Any]:
        """Get queue statistics."""
        self._cleanup_expired()

        pending = list(self._pending.values())
        return {
            "pending_count": len([a for a in pending if a.is_pending]),
            "by_priority": {
                p.value: len([a for a in pending if a.priority == p and a.is_pending])
                for p in Priority
            },
            "history_count": len(self._history),
            "approved_count": len([a for a in self._history if a.status == ApprovalStatus.APPROVED]),
            "denied_count": len([a for a in self._history if a.status == ApprovalStatus.DENIED]),
            "expired_count": len([a for a in self._history if a.status == ApprovalStatus.EXPIRED]),
        }


# Global approval queue
approval_queue = ApprovalQueue()
