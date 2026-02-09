"""
Escalation rules and routing for HITL workflows.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable

import structlog

from src.core.constants import ESCALATION_RULES
from src.core.types import Priority

logger = structlog.get_logger(__name__)


class EscalationTrigger(str, Enum):
    """Types of escalation triggers."""

    LOW_CONFIDENCE = "low_confidence"
    HIGH_VALUE = "high_value"
    VIP_GUEST = "vip_guest"
    COMPLAINT = "complaint"
    SENSITIVE_ACTION = "sensitive_action"
    ANOMALY = "anomaly"
    EXPLICIT_REQUEST = "explicit_request"
    SLA_BREACH = "sla_breach"
    REPEATED_FAILURE = "repeated_failure"


@dataclass
class EscalationRule:
    """Defines an escalation rule."""

    name: str
    trigger: EscalationTrigger
    priority: Priority = Priority.MEDIUM
    auto_escalate: bool = False
    condition: Callable[[dict[str, Any]], bool] | None = None
    target_team: str | None = None
    notification_channels: list[str] = field(default_factory=lambda: ["email"])
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class EscalationEvent:
    """Represents an escalation event."""

    id: str
    rule_name: str
    trigger: EscalationTrigger
    priority: Priority
    source_agent: str
    context: dict[str, Any]
    created_at: datetime = field(default_factory=datetime.utcnow)
    target_team: str | None = None
    resolved: bool = False
    resolved_at: datetime | None = None
    resolved_by: str | None = None


class EscalationManager:
    """
    Manages escalation rules and routing.
    """

    def __init__(self):
        self._rules: dict[str, EscalationRule] = {}
        self._events: list[EscalationEvent] = []
        self._handlers: dict[str, Callable[[EscalationEvent], Any]] = {}
        self._setup_default_rules()

    def _setup_default_rules(self) -> None:
        """Set up default escalation rules."""
        # Low confidence escalation
        self.register_rule(
            EscalationRule(
                name="low_confidence",
                trigger=EscalationTrigger.LOW_CONFIDENCE,
                priority=Priority.MEDIUM,
                auto_escalate=True,
                condition=lambda ctx: ctx.get("confidence", 1.0) < 0.5,
            )
        )

        # VIP guest escalation
        self.register_rule(
            EscalationRule(
                name="vip_guest",
                trigger=EscalationTrigger.VIP_GUEST,
                priority=Priority.HIGH,
                auto_escalate=True,
                condition=lambda ctx: ctx.get("is_vip", False),
                target_team="vip_services",
            )
        )

        # Complaint escalation
        self.register_rule(
            EscalationRule(
                name="complaint",
                trigger=EscalationTrigger.COMPLAINT,
                priority=Priority.HIGH,
                auto_escalate=True,
                condition=lambda ctx: ctx.get("category") == "complaint",
                target_team="guest_relations",
            )
        )

        # High value action escalation
        self.register_rule(
            EscalationRule(
                name="high_value_refund",
                trigger=EscalationTrigger.HIGH_VALUE,
                priority=Priority.HIGH,
                auto_escalate=False,
                condition=lambda ctx: (
                    ctx.get("action") == "refund" and
                    ctx.get("amount", 0) > 500
                ),
                target_team="finance",
            )
        )

        # SLA breach escalation
        self.register_rule(
            EscalationRule(
                name="sla_breach",
                trigger=EscalationTrigger.SLA_BREACH,
                priority=Priority.CRITICAL,
                auto_escalate=True,
                target_team="operations",
            )
        )

    def register_rule(self, rule: EscalationRule) -> None:
        """Register an escalation rule."""
        self._rules[rule.name] = rule
        logger.info("Escalation rule registered", rule_name=rule.name)

    def unregister_rule(self, rule_name: str) -> None:
        """Unregister an escalation rule."""
        if rule_name in self._rules:
            del self._rules[rule_name]

    def register_handler(
        self,
        trigger: EscalationTrigger,
        handler: Callable[[EscalationEvent], Any],
    ) -> None:
        """Register a handler for escalation events."""
        self._handlers[trigger.value] = handler

    def check_escalation(
        self,
        context: dict[str, Any],
        source_agent: str,
    ) -> list[EscalationRule]:
        """
        Check if any escalation rules are triggered.

        Args:
            context: Context data to evaluate
            source_agent: Agent that triggered the check

        Returns:
            List of triggered rules
        """
        triggered = []

        for rule in self._rules.values():
            if rule.condition and rule.condition(context):
                triggered.append(rule)
                logger.debug(
                    "Escalation rule triggered",
                    rule_name=rule.name,
                    source_agent=source_agent,
                )

        return triggered

    def escalate(
        self,
        rule_name: str,
        context: dict[str, Any],
        source_agent: str,
    ) -> EscalationEvent:
        """
        Create an escalation event.

        Args:
            rule_name: Name of the triggered rule
            context: Context data
            source_agent: Agent that triggered escalation

        Returns:
            Created EscalationEvent
        """
        rule = self._rules.get(rule_name)
        if not rule:
            raise ValueError(f"Unknown escalation rule: {rule_name}")

        from uuid import uuid4

        event = EscalationEvent(
            id=str(uuid4()),
            rule_name=rule_name,
            trigger=rule.trigger,
            priority=rule.priority,
            source_agent=source_agent,
            context=context,
            target_team=rule.target_team,
        )

        self._events.append(event)

        logger.warning(
            "Escalation created",
            event_id=event.id,
            rule_name=rule_name,
            trigger=rule.trigger.value,
            priority=rule.priority.value,
            source_agent=source_agent,
        )

        # Call handler if registered
        handler = self._handlers.get(rule.trigger.value)
        if handler:
            try:
                handler(event)
            except Exception as e:
                logger.error(
                    "Escalation handler failed",
                    event_id=event.id,
                    error=str(e),
                )

        return event

    def auto_escalate(
        self,
        context: dict[str, Any],
        source_agent: str,
    ) -> list[EscalationEvent]:
        """
        Automatically check and escalate based on rules.

        Args:
            context: Context data
            source_agent: Source agent

        Returns:
            List of created escalation events
        """
        triggered_rules = self.check_escalation(context, source_agent)
        events = []

        for rule in triggered_rules:
            if rule.auto_escalate:
                event = self.escalate(rule.name, context, source_agent)
                events.append(event)

        return events

    def resolve(
        self,
        event_id: str,
        resolved_by: str,
    ) -> EscalationEvent | None:
        """
        Mark an escalation as resolved.

        Args:
            event_id: Event ID
            resolved_by: Who resolved it

        Returns:
            Updated event or None if not found
        """
        for event in self._events:
            if event.id == event_id and not event.resolved:
                event.resolved = True
                event.resolved_at = datetime.utcnow()
                event.resolved_by = resolved_by

                logger.info(
                    "Escalation resolved",
                    event_id=event_id,
                    resolved_by=resolved_by,
                )

                return event

        return None

    def get_active_escalations(
        self,
        priority: Priority | None = None,
        target_team: str | None = None,
    ) -> list[EscalationEvent]:
        """Get active (unresolved) escalations."""
        active = [e for e in self._events if not e.resolved]

        if priority:
            active = [e for e in active if e.priority == priority]

        if target_team:
            active = [e for e in active if e.target_team == target_team]

        # Sort by priority and time
        priority_order = {
            Priority.CRITICAL: 0,
            Priority.HIGH: 1,
            Priority.MEDIUM: 2,
            Priority.LOW: 3,
        }
        active.sort(
            key=lambda e: (priority_order.get(e.priority, 99), e.created_at)
        )

        return active

    def get_stats(self) -> dict[str, Any]:
        """Get escalation statistics."""
        active = [e for e in self._events if not e.resolved]
        resolved = [e for e in self._events if e.resolved]

        return {
            "total_events": len(self._events),
            "active_count": len(active),
            "resolved_count": len(resolved),
            "by_priority": {
                p.value: len([e for e in active if e.priority == p])
                for p in Priority
            },
            "by_trigger": {
                t.value: len([e for e in self._events if e.trigger == t])
                for t in EscalationTrigger
            },
            "rules_count": len(self._rules),
        }


def should_escalate(
    confidence: float,
    threshold: float = 0.7,
    context: dict[str, Any] | None = None,
) -> bool:
    """
    Determine if an action should be escalated based on confidence.

    Args:
        confidence: Confidence score (0-1)
        threshold: Confidence threshold
        context: Additional context

    Returns:
        True if should escalate
    """
    if confidence < threshold:
        return True

    if context:
        # Check for VIP
        if context.get("is_vip"):
            return True

        # Check for high value
        if context.get("amount", 0) > 500:
            return True

        # Check for complaint
        if context.get("category") == "complaint":
            return True

    return False


# Global escalation manager
escalation_manager = EscalationManager()
