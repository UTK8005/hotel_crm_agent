"""
HITL (Human-in-the-Loop) module - Approval queues, escalation, notifications, and overrides.
"""

from src.hitl.approval_queue import (
    ApprovalQueue,
    PendingApproval,
    approval_queue,
)
from src.hitl.escalation import (
    EscalationEvent,
    EscalationManager,
    EscalationRule,
    EscalationTrigger,
    escalation_manager,
    should_escalate,
)
from src.hitl.notification import (
    EmailNotificationSender,
    Notification,
    NotificationManager,
    NotificationSender,
    NotificationUrgency,
    SMSNotificationSender,
    WebhookNotificationSender,
    notification_manager,
)
from src.hitl.override import (
    Override,
    OverrideManager,
    OverrideType,
    override_manager,
)

__all__ = [
    # Approval queue
    "ApprovalQueue",
    "PendingApproval",
    "approval_queue",
    # Escalation
    "EscalationManager",
    "EscalationRule",
    "EscalationEvent",
    "EscalationTrigger",
    "escalation_manager",
    "should_escalate",
    # Notification
    "NotificationManager",
    "NotificationSender",
    "EmailNotificationSender",
    "SMSNotificationSender",
    "WebhookNotificationSender",
    "Notification",
    "NotificationUrgency",
    "notification_manager",
    # Override
    "OverrideManager",
    "Override",
    "OverrideType",
    "override_manager",
]
