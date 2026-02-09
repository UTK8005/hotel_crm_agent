"""
Manual override handling for HITL workflows.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class OverrideType(str, Enum):
    """Types of manual overrides."""

    FORCE_APPROVE = "force_approve"
    FORCE_DENY = "force_deny"
    MODIFY_OUTPUT = "modify_output"
    SKIP_ACTION = "skip_action"
    RETRY_ACTION = "retry_action"
    REASSIGN = "reassign"
    PAUSE_WORKFLOW = "pause_workflow"
    RESUME_WORKFLOW = "resume_workflow"
    CANCEL_WORKFLOW = "cancel_workflow"


@dataclass
class Override:
    """Represents a manual override action."""

    id: str
    type: OverrideType
    target_id: str  # workflow_id, agent_id, or action_id being overridden
    target_type: str  # "workflow", "agent", "action", "approval"
    performed_by: str
    reason: str
    original_value: Any = None
    new_value: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


class OverrideManager:
    """
    Manages manual override actions.
    """

    def __init__(self):
        self._overrides: list[Override] = []
        self._active_pauses: dict[str, Override] = {}  # workflow_id -> pause override

    def record_override(
        self,
        override_type: OverrideType,
        target_id: str,
        target_type: str,
        performed_by: str,
        reason: str,
        original_value: Any = None,
        new_value: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Override:
        """
        Record a manual override.

        Args:
            override_type: Type of override
            target_id: ID of target being overridden
            target_type: Type of target
            performed_by: Who performed the override
            reason: Reason for override
            original_value: Original value being overridden
            new_value: New value after override
            metadata: Additional metadata

        Returns:
            Created Override record
        """
        from uuid import uuid4

        override = Override(
            id=str(uuid4()),
            type=override_type,
            target_id=target_id,
            target_type=target_type,
            performed_by=performed_by,
            reason=reason,
            original_value=original_value,
            new_value=new_value,
            metadata=metadata or {},
        )

        self._overrides.append(override)

        logger.warning(
            "Manual override recorded",
            override_id=override.id,
            type=override_type.value,
            target_id=target_id,
            target_type=target_type,
            performed_by=performed_by,
            reason=reason,
        )

        # Handle workflow pauses
        if override_type == OverrideType.PAUSE_WORKFLOW:
            self._active_pauses[target_id] = override
        elif override_type == OverrideType.RESUME_WORKFLOW:
            self._active_pauses.pop(target_id, None)
        elif override_type == OverrideType.CANCEL_WORKFLOW:
            self._active_pauses.pop(target_id, None)

        return override

    def force_approve(
        self,
        approval_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Force approve an approval request."""
        return self.record_override(
            override_type=OverrideType.FORCE_APPROVE,
            target_id=approval_id,
            target_type="approval",
            performed_by=performed_by,
            reason=reason,
        )

    def force_deny(
        self,
        approval_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Force deny an approval request."""
        return self.record_override(
            override_type=OverrideType.FORCE_DENY,
            target_id=approval_id,
            target_type="approval",
            performed_by=performed_by,
            reason=reason,
        )

    def modify_output(
        self,
        agent_id: str,
        workflow_id: str,
        performed_by: str,
        reason: str,
        original_output: Any,
        modified_output: Any,
    ) -> Override:
        """Modify an agent's output."""
        return self.record_override(
            override_type=OverrideType.MODIFY_OUTPUT,
            target_id=agent_id,
            target_type="agent",
            performed_by=performed_by,
            reason=reason,
            original_value=original_output,
            new_value=modified_output,
            metadata={"workflow_id": workflow_id},
        )

    def skip_action(
        self,
        action_id: str,
        workflow_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Skip a planned action."""
        return self.record_override(
            override_type=OverrideType.SKIP_ACTION,
            target_id=action_id,
            target_type="action",
            performed_by=performed_by,
            reason=reason,
            metadata={"workflow_id": workflow_id},
        )

    def retry_action(
        self,
        action_id: str,
        workflow_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Retry a failed action."""
        return self.record_override(
            override_type=OverrideType.RETRY_ACTION,
            target_id=action_id,
            target_type="action",
            performed_by=performed_by,
            reason=reason,
            metadata={"workflow_id": workflow_id},
        )

    def pause_workflow(
        self,
        workflow_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Pause a running workflow."""
        return self.record_override(
            override_type=OverrideType.PAUSE_WORKFLOW,
            target_id=workflow_id,
            target_type="workflow",
            performed_by=performed_by,
            reason=reason,
        )

    def resume_workflow(
        self,
        workflow_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Resume a paused workflow."""
        return self.record_override(
            override_type=OverrideType.RESUME_WORKFLOW,
            target_id=workflow_id,
            target_type="workflow",
            performed_by=performed_by,
            reason=reason,
        )

    def cancel_workflow(
        self,
        workflow_id: str,
        performed_by: str,
        reason: str,
    ) -> Override:
        """Cancel a workflow."""
        return self.record_override(
            override_type=OverrideType.CANCEL_WORKFLOW,
            target_id=workflow_id,
            target_type="workflow",
            performed_by=performed_by,
            reason=reason,
        )

    def is_workflow_paused(self, workflow_id: str) -> bool:
        """Check if a workflow is paused."""
        return workflow_id in self._active_pauses

    def get_pause_info(self, workflow_id: str) -> Override | None:
        """Get pause information for a workflow."""
        return self._active_pauses.get(workflow_id)

    def get_overrides(
        self,
        target_id: str | None = None,
        target_type: str | None = None,
        override_type: OverrideType | None = None,
        limit: int = 100,
    ) -> list[Override]:
        """Get override history with optional filters."""
        overrides = self._overrides[-limit:]

        if target_id:
            overrides = [o for o in overrides if o.target_id == target_id]

        if target_type:
            overrides = [o for o in overrides if o.target_type == target_type]

        if override_type:
            overrides = [o for o in overrides if o.type == override_type]

        return overrides

    def get_stats(self) -> dict[str, Any]:
        """Get override statistics."""
        return {
            "total_overrides": len(self._overrides),
            "active_pauses": len(self._active_pauses),
            "by_type": {
                t.value: len([o for o in self._overrides if o.type == t])
                for t in OverrideType
            },
            "by_target_type": {
                target: len([o for o in self._overrides if o.target_type == target])
                for target in ["workflow", "agent", "action", "approval"]
            },
        }


# Global override manager
override_manager = OverrideManager()
