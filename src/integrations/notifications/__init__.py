"""
Notification service integrations (Email, SMS).
"""

from src.integrations.notifications.email import (
    EmailMessage,
    EmailService,
    get_email_service,
)
from src.integrations.notifications.sms import (
    SMSMessage,
    SMSService,
    get_sms_service,
)

__all__ = [
    "EmailMessage",
    "EmailService",
    "get_email_service",
    "SMSMessage",
    "SMSService",
    "get_sms_service",
]
