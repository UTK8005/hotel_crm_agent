"""
Notification system for HITL alerts and approvals.
"""

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

import structlog

from src.core.types import NotificationChannel, Priority

logger = structlog.get_logger(__name__)


class NotificationUrgency(str, Enum):
    """Urgency levels for notifications."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Notification:
    """Represents a notification to be sent."""

    id: str
    channel: NotificationChannel
    recipient: str
    subject: str
    body: str
    urgency: NotificationUrgency = NotificationUrgency.NORMAL
    metadata: dict[str, Any] | None = None
    created_at: datetime = None
    sent_at: datetime | None = None
    delivered: bool = False
    error: str | None = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()


class NotificationSender(ABC):
    """Abstract base class for notification senders."""

    @abstractmethod
    async def send(self, notification: Notification) -> bool:
        """Send a notification."""
        pass

    @abstractmethod
    def supports_channel(self, channel: NotificationChannel) -> bool:
        """Check if this sender supports a channel."""
        pass


class EmailNotificationSender(NotificationSender):
    """Email notification sender."""

    def __init__(self, api_key: str | None = None, from_email: str | None = None):
        from src.core.config import settings

        self.api_key = api_key or settings.sendgrid_api_key
        self.from_email = from_email or settings.sendgrid_from_email

    def supports_channel(self, channel: NotificationChannel) -> bool:
        return channel == NotificationChannel.EMAIL

    async def send(self, notification: Notification) -> bool:
        """Send an email notification."""
        if not self.api_key:
            logger.warning("Email API key not configured")
            return False

        try:
            # Simulated send - replace with actual SendGrid implementation
            logger.info(
                "Sending email notification",
                recipient=notification.recipient,
                subject=notification.subject,
            )

            # In production, use SendGrid SDK:
            # from sendgrid import SendGridAPIClient
            # from sendgrid.helpers.mail import Mail
            # message = Mail(
            #     from_email=self.from_email,
            #     to_emails=notification.recipient,
            #     subject=notification.subject,
            #     html_content=notification.body,
            # )
            # sg = SendGridAPIClient(self.api_key)
            # response = sg.send(message)

            notification.sent_at = datetime.utcnow()
            notification.delivered = True
            return True

        except Exception as e:
            logger.error(
                "Failed to send email",
                recipient=notification.recipient,
                error=str(e),
            )
            notification.error = str(e)
            return False


class SMSNotificationSender(NotificationSender):
    """SMS notification sender."""

    def __init__(
        self,
        account_sid: str | None = None,
        auth_token: str | None = None,
        from_number: str | None = None,
    ):
        from src.core.config import settings

        self.account_sid = account_sid or settings.twilio_account_sid
        self.auth_token = auth_token or settings.twilio_auth_token
        self.from_number = from_number or settings.twilio_from_number

    def supports_channel(self, channel: NotificationChannel) -> bool:
        return channel == NotificationChannel.SMS

    async def send(self, notification: Notification) -> bool:
        """Send an SMS notification."""
        if not self.account_sid or not self.auth_token:
            logger.warning("SMS credentials not configured")
            return False

        try:
            logger.info(
                "Sending SMS notification",
                recipient=notification.recipient,
            )

            # In production, use Twilio SDK:
            # from twilio.rest import Client
            # client = Client(self.account_sid, self.auth_token)
            # message = client.messages.create(
            #     body=notification.body,
            #     from_=self.from_number,
            #     to=notification.recipient,
            # )

            notification.sent_at = datetime.utcnow()
            notification.delivered = True
            return True

        except Exception as e:
            logger.error(
                "Failed to send SMS",
                recipient=notification.recipient,
                error=str(e),
            )
            notification.error = str(e)
            return False


class WebhookNotificationSender(NotificationSender):
    """Webhook notification sender."""

    def __init__(self, default_url: str | None = None):
        self.default_url = default_url

    def supports_channel(self, channel: NotificationChannel) -> bool:
        return channel == NotificationChannel.WEBHOOK

    async def send(self, notification: Notification) -> bool:
        """Send a webhook notification."""
        url = (
            notification.metadata.get("webhook_url")
            if notification.metadata
            else None
        ) or self.default_url

        if not url:
            logger.warning("No webhook URL configured")
            return False

        try:
            import httpx

            async with httpx.AsyncClient() as client:
                payload = {
                    "id": notification.id,
                    "subject": notification.subject,
                    "body": notification.body,
                    "urgency": notification.urgency.value,
                    "timestamp": notification.created_at.isoformat(),
                    "metadata": notification.metadata,
                }

                response = await client.post(url, json=payload, timeout=10)
                response.raise_for_status()

            notification.sent_at = datetime.utcnow()
            notification.delivered = True
            return True

        except Exception as e:
            logger.error(
                "Failed to send webhook",
                url=url,
                error=str(e),
            )
            notification.error = str(e)
            return False


class NotificationManager:
    """
    Manages notification sending across multiple channels.
    """

    def __init__(self):
        self._senders: list[NotificationSender] = []
        self._history: list[Notification] = []
        self._max_history = 1000

        # Register default senders
        self.register_sender(EmailNotificationSender())
        self.register_sender(SMSNotificationSender())
        self.register_sender(WebhookNotificationSender())

    def register_sender(self, sender: NotificationSender) -> None:
        """Register a notification sender."""
        self._senders.append(sender)

    def _get_sender(self, channel: NotificationChannel) -> NotificationSender | None:
        """Get a sender for a channel."""
        for sender in self._senders:
            if sender.supports_channel(channel):
                return sender
        return None

    async def send(self, notification: Notification) -> bool:
        """
        Send a notification.

        Args:
            notification: Notification to send

        Returns:
            True if sent successfully
        """
        sender = self._get_sender(notification.channel)
        if not sender:
            logger.error(
                "No sender found for channel",
                channel=notification.channel.value,
            )
            return False

        success = await sender.send(notification)
        self._history.append(notification)

        # Trim history
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        return success

    async def send_multi_channel(
        self,
        channels: list[NotificationChannel],
        recipient_map: dict[NotificationChannel, str],
        subject: str,
        body: str,
        urgency: NotificationUrgency = NotificationUrgency.NORMAL,
        metadata: dict[str, Any] | None = None,
    ) -> dict[NotificationChannel, bool]:
        """
        Send notification to multiple channels.

        Args:
            channels: Channels to send to
            recipient_map: Map of channel to recipient
            subject: Notification subject
            body: Notification body
            urgency: Urgency level
            metadata: Additional metadata

        Returns:
            Map of channel to success status
        """
        from uuid import uuid4

        results = {}
        tasks = []

        for channel in channels:
            recipient = recipient_map.get(channel)
            if not recipient:
                results[channel] = False
                continue

            notification = Notification(
                id=str(uuid4()),
                channel=channel,
                recipient=recipient,
                subject=subject,
                body=body,
                urgency=urgency,
                metadata=metadata,
            )

            tasks.append(self.send(notification))

        if tasks:
            task_results = await asyncio.gather(*tasks, return_exceptions=True)
            for i, channel in enumerate(
                [c for c in channels if c in recipient_map]
            ):
                if isinstance(task_results[i], Exception):
                    results[channel] = False
                else:
                    results[channel] = task_results[i]

        return results

    async def notify_approval_required(
        self,
        approval_id: str,
        action: str,
        description: str,
        priority: Priority,
        recipients: dict[NotificationChannel, str],
    ) -> dict[NotificationChannel, bool]:
        """
        Send notification that approval is required.

        Args:
            approval_id: Approval request ID
            action: Action requiring approval
            description: Description of the action
            priority: Priority level
            recipients: Channel to recipient mapping

        Returns:
            Results per channel
        """
        urgency_map = {
            Priority.LOW: NotificationUrgency.LOW,
            Priority.MEDIUM: NotificationUrgency.NORMAL,
            Priority.HIGH: NotificationUrgency.HIGH,
            Priority.CRITICAL: NotificationUrgency.URGENT,
        }

        subject = f"[{priority.value.upper()}] Approval Required: {action}"
        body = f"""
An action requires your approval:

Action: {action}
Description: {description}
Priority: {priority.value}
Approval ID: {approval_id}

Please review and approve or deny this request.
        """.strip()

        return await self.send_multi_channel(
            channels=list(recipients.keys()),
            recipient_map=recipients,
            subject=subject,
            body=body,
            urgency=urgency_map.get(priority, NotificationUrgency.NORMAL),
            metadata={"approval_id": approval_id, "action": action},
        )

    async def notify_escalation(
        self,
        event_id: str,
        trigger: str,
        description: str,
        priority: Priority,
        recipients: dict[NotificationChannel, str],
    ) -> dict[NotificationChannel, bool]:
        """
        Send escalation notification.

        Args:
            event_id: Escalation event ID
            trigger: What triggered the escalation
            description: Description
            priority: Priority level
            recipients: Channel to recipient mapping

        Returns:
            Results per channel
        """
        urgency_map = {
            Priority.LOW: NotificationUrgency.LOW,
            Priority.MEDIUM: NotificationUrgency.NORMAL,
            Priority.HIGH: NotificationUrgency.HIGH,
            Priority.CRITICAL: NotificationUrgency.URGENT,
        }

        subject = f"[ESCALATION] {trigger}"
        body = f"""
An issue has been escalated:

Trigger: {trigger}
Description: {description}
Priority: {priority.value}
Event ID: {event_id}

Please review and take appropriate action.
        """.strip()

        return await self.send_multi_channel(
            channels=list(recipients.keys()),
            recipient_map=recipients,
            subject=subject,
            body=body,
            urgency=urgency_map.get(priority, NotificationUrgency.HIGH),
            metadata={"event_id": event_id, "trigger": trigger},
        )

    def get_history(
        self,
        channel: NotificationChannel | None = None,
        limit: int = 100,
    ) -> list[Notification]:
        """Get notification history."""
        history = self._history[-limit:]

        if channel:
            history = [n for n in history if n.channel == channel]

        return history


# Global notification manager
notification_manager = NotificationManager()
