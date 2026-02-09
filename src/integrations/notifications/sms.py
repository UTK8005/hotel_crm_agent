"""
SMS notification integration using Twilio.
"""

from dataclasses import dataclass
from typing import Any

import structlog

from src.core.config import settings
from src.core.exceptions import NotificationError

logger = structlog.get_logger(__name__)


@dataclass
class SMSMessage:
    """SMS message structure."""

    to: str
    body: str
    from_number: str | None = None


class SMSService:
    """
    SMS service using Twilio.
    """

    def __init__(
        self,
        account_sid: str | None = None,
        auth_token: str | None = None,
        from_number: str | None = None,
    ):
        self.account_sid = account_sid or settings.twilio_account_sid
        self.auth_token = auth_token or settings.twilio_auth_token
        self.from_number = from_number or settings.twilio_from_number
        self._client = None

    def _get_client(self):
        """Get Twilio client."""
        if self._client is None and self.account_sid and self.auth_token:
            try:
                from twilio.rest import Client

                self._client = Client(self.account_sid, self.auth_token)
            except ImportError:
                logger.warning("Twilio not installed")
        return self._client

    async def send(self, message: SMSMessage) -> dict[str, Any]:
        """
        Send an SMS.

        Args:
            message: SMS message to send

        Returns:
            Send result with status
        """
        if not self.account_sid or not self.auth_token:
            logger.warning("Twilio credentials not configured, SMS not sent")
            return {"success": False, "error": "Credentials not configured"}

        try:
            client = self._get_client()
            if client:
                twilio_message = client.messages.create(
                    body=message.body,
                    from_=message.from_number or self.from_number,
                    to=message.to,
                )

                logger.info(
                    "SMS sent",
                    to=message.to,
                    sid=twilio_message.sid,
                    status=twilio_message.status,
                )

                return {
                    "success": True,
                    "message_sid": twilio_message.sid,
                    "status": twilio_message.status,
                }
            else:
                return {"success": False, "error": "Client not initialized"}

        except Exception as e:
            logger.error("Failed to send SMS", error=str(e))
            raise NotificationError(f"Failed to send SMS: {str(e)}", channel="sms")

    async def send_simple(
        self,
        to: str,
        body: str,
    ) -> dict[str, Any]:
        """Send a simple SMS."""
        return await self.send(SMSMessage(to=to, body=body))

    async def send_booking_confirmation(
        self,
        to: str,
        confirmation_number: str,
        check_in: str,
    ) -> dict[str, Any]:
        """Send booking confirmation SMS."""
        body = f"Your booking is confirmed! Confirmation: {confirmation_number}. Check-in: {check_in}. We look forward to your arrival!"
        return await self.send_simple(to, body)

    async def send_check_in_reminder(
        self,
        to: str,
        guest_name: str,
        check_in_time: str = "3:00 PM",
    ) -> dict[str, Any]:
        """Send check-in reminder SMS."""
        body = f"Hi {guest_name}! Reminder: Check-in is available from {check_in_time} today. See you soon!"
        return await self.send_simple(to, body)

    async def send_service_update(
        self,
        to: str,
        request_id: str,
        status: str,
    ) -> dict[str, Any]:
        """Send service request status update SMS."""
        body = f"Service request {request_id} update: {status}. Questions? Contact the front desk."
        return await self.send_simple(to, body)

    async def send_checkout_reminder(
        self,
        to: str,
        checkout_time: str = "11:00 AM",
    ) -> dict[str, Any]:
        """Send checkout reminder SMS."""
        body = f"Checkout reminder: Please checkout by {checkout_time}. Need late checkout? Contact the front desk."
        return await self.send_simple(to, body)


# Factory function
def get_sms_service() -> SMSService:
    """Get SMS service instance."""
    return SMSService()
