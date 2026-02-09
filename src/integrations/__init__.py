"""
Integration adapters for external systems.
"""

from src.integrations.base import BaseAdapter, IntegrationConfig, MockAdapter
from src.integrations.crm.adapter import CRMAdapter, get_crm_adapter
from src.integrations.pms.adapter import PMSAdapter, get_pms_adapter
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
    # Base
    "BaseAdapter",
    "IntegrationConfig",
    "MockAdapter",
    # CRM
    "CRMAdapter",
    "get_crm_adapter",
    # PMS
    "PMSAdapter",
    "get_pms_adapter",
    # Notifications
    "EmailMessage",
    "EmailService",
    "get_email_service",
    "SMSMessage",
    "SMSService",
    "get_sms_service",
]
