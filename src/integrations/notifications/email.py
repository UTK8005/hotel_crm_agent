"""
Email notification integration using SendGrid.
"""

from dataclasses import dataclass
from typing import Any

import structlog

from src.core.config import settings
from src.core.exceptions import NotificationError

logger = structlog.get_logger(__name__)


@dataclass
class EmailMessage:
    """Email message structure."""

    to: str | list[str]
    subject: str
    body: str
    html_body: str | None = None
    from_email: str | None = None
    reply_to: str | None = None
    cc: list[str] | None = None
    bcc: list[str] | None = None
    attachments: list[dict[str, Any]] | None = None
    template_id: str | None = None
    template_data: dict[str, Any] | None = None


class EmailService:
    """
    Email service using SendGrid.
    """

    def __init__(
        self,
        api_key: str | None = None,
        from_email: str | None = None,
    ):
        self.api_key = api_key or settings.sendgrid_api_key
        self.from_email = from_email or settings.sendgrid_from_email
        self._client = None

    def _get_client(self):
        """Get SendGrid client."""
        if self._client is None and self.api_key:
            try:
                from sendgrid import SendGridAPIClient

                self._client = SendGridAPIClient(self.api_key)
            except ImportError:
                logger.warning("SendGrid not installed")
        return self._client

    async def send(self, message: EmailMessage) -> dict[str, Any]:
        """
        Send an email.

        Args:
            message: Email message to send

        Returns:
            Send result with status
        """
        if not self.api_key:
            logger.warning("SendGrid API key not configured, email not sent")
            return {"success": False, "error": "API key not configured"}

        try:
            from sendgrid.helpers.mail import Mail, Attachment, FileContent, FileName, FileType

            # Build recipients
            to_emails = message.to if isinstance(message.to, list) else [message.to]

            # Create mail object
            mail = Mail(
                from_email=message.from_email or self.from_email,
                to_emails=to_emails,
                subject=message.subject,
                plain_text_content=message.body,
                html_content=message.html_body,
            )

            # Add CC/BCC if provided
            if message.cc:
                for cc in message.cc:
                    mail.add_cc(cc)

            if message.bcc:
                for bcc in message.bcc:
                    mail.add_bcc(bcc)

            # Add reply-to if provided
            if message.reply_to:
                mail.reply_to = message.reply_to

            # Use template if provided
            if message.template_id:
                mail.template_id = message.template_id
                if message.template_data:
                    mail.dynamic_template_data = message.template_data

            # Send
            client = self._get_client()
            if client:
                response = client.send(mail)

                logger.info(
                    "Email sent",
                    to=to_emails,
                    subject=message.subject,
                    status_code=response.status_code,
                )

                return {
                    "success": response.status_code in [200, 201, 202],
                    "status_code": response.status_code,
                    "message_id": response.headers.get("X-Message-Id"),
                }
            else:
                return {"success": False, "error": "Client not initialized"}

        except Exception as e:
            logger.error("Failed to send email", error=str(e))
            raise NotificationError(f"Failed to send email: {str(e)}", channel="email")

    async def send_template(
        self,
        to: str | list[str],
        template_id: str,
        template_data: dict[str, Any],
        subject: str | None = None,
    ) -> dict[str, Any]:
        """Send an email using a template."""
        message = EmailMessage(
            to=to,
            subject=subject or "",
            body="",
            template_id=template_id,
            template_data=template_data,
        )
        return await self.send(message)

    async def send_booking_confirmation(
        self,
        to: str,
        guest_name: str,
        confirmation_number: str,
        check_in: str,
        check_out: str,
        room_type: str,
        **extra_data,
    ) -> dict[str, Any]:
        """Send booking confirmation email."""
        subject = f"Booking Confirmation - {confirmation_number}"
        body = f"""
Dear {guest_name},

Thank you for your reservation!

Confirmation Number: {confirmation_number}
Check-in: {check_in}
Check-out: {check_out}
Room Type: {room_type}

We look forward to welcoming you!

Best regards,
The Hotel Team
        """.strip()

        return await self.send(
            EmailMessage(to=to, subject=subject, body=body)
        )

    async def send_pre_arrival(
        self,
        to: str,
        guest_name: str,
        check_in: str,
        **extra_data,
    ) -> dict[str, Any]:
        """Send pre-arrival email."""
        subject = f"Your Stay Begins Soon - {check_in}"
        body = f"""
Dear {guest_name},

We're excited to welcome you soon!

Your check-in date: {check_in}
Check-in time: 3:00 PM

Is there anything special we can prepare for your arrival?

Best regards,
The Hotel Team
        """.strip()

        return await self.send(
            EmailMessage(to=to, subject=subject, body=body)
        )

    async def send_post_stay(
        self,
        to: str,
        guest_name: str,
        check_out: str,
        survey_link: str | None = None,
        **extra_data,
    ) -> dict[str, Any]:
        """Send post-stay thank you email."""
        subject = "Thank You for Staying With Us!"
        body = f"""
Dear {guest_name},

Thank you for choosing to stay with us!

We hope you enjoyed your visit. Your feedback is important to us.

{f'Please share your experience: {survey_link}' if survey_link else ''}

We hope to see you again soon!

Best regards,
The Hotel Team
        """.strip()

        return await self.send(
            EmailMessage(to=to, subject=subject, body=body)
        )


# Factory function
def get_email_service() -> EmailService:
    """Get email service instance."""
    return EmailService()
