"""
Database module - Models, connection, and repositories.
"""

from src.db.database import (
    async_session_factory,
    close_db,
    engine,
    get_session,
    get_session_context,
    init_db,
)
from src.db.models import (
    AgentExecution,
    ApprovalRequest,
    AuditLog,
    Base,
    Booking,
    Conversation,
    ConversationMessage,
    Guest,
    Lead,
    LeadActivity,
    ServiceRequest,
    WorkflowExecution,
)
from src.db.repositories import (
    AgentExecutionRepository,
    ApprovalRequestRepository,
    AuditLogRepository,
    BookingRepository,
    ConversationMessageRepository,
    ConversationRepository,
    GuestRepository,
    LeadActivityRepository,
    LeadRepository,
    ServiceRequestRepository,
    WorkflowExecutionRepository,
)

__all__ = [
    # Database
    "engine",
    "async_session_factory",
    "get_session",
    "get_session_context",
    "init_db",
    "close_db",
    # Models
    "Base",
    "Guest",
    "Booking",
    "Lead",
    "LeadActivity",
    "ServiceRequest",
    "Conversation",
    "ConversationMessage",
    "WorkflowExecution",
    "AgentExecution",
    "ApprovalRequest",
    "AuditLog",
    # Repositories
    "GuestRepository",
    "BookingRepository",
    "LeadRepository",
    "LeadActivityRepository",
    "ServiceRequestRepository",
    "ConversationRepository",
    "ConversationMessageRepository",
    "WorkflowExecutionRepository",
    "AgentExecutionRepository",
    "ApprovalRequestRepository",
    "AuditLogRepository",
]
