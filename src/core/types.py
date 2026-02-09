"""
Type definitions and aliases used throughout the system.
"""

from datetime import datetime
from enum import Enum
from typing import Any, TypeAlias
from uuid import UUID

from pydantic import BaseModel, Field


# Type aliases
AgentID: TypeAlias = str
WorkflowID: TypeAlias = str
SessionID: TypeAlias = str
ApprovalID: TypeAlias = str
BookingID: TypeAlias = str
GuestID: TypeAlias = str
LeadID: TypeAlias = str
ServiceRequestID: TypeAlias = str

JSONDict: TypeAlias = dict[str, Any]
JSONList: TypeAlias = list[Any]
JSON: TypeAlias = JSONDict | JSONList | str | int | float | bool | None


# Enums
class AgentType(str, Enum):
    """Types of agents in the system."""

    GUEST_ONBOARDING = "guest_onboarding"
    GUEST_COMMUNICATION = "guest_communication"
    BOOKING_PRE_STAY = "booking_pre_stay"
    BOOKING_IN_STAY = "booking_in_stay"
    BOOKING_POST_STAY = "booking_post_stay"
    LEAD_QUALIFICATION = "lead_qualification"
    LEAD_FOLLOWUP = "lead_followup"
    SERVICE_REQUEST = "service_request"
    SERVICE_ESCALATION = "service_escalation"


class WorkflowStatus(str, Enum):
    """Status of a workflow execution."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ApprovalStatus(str, Enum):
    """Status of a HITL approval request."""

    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Priority(str, Enum):
    """Priority levels for actions and escalations."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class BookingStatus(str, Enum):
    """Status of a hotel booking."""

    INQUIRY = "inquiry"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class LeadStatus(str, Enum):
    """Status of a sales lead."""

    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    PROPOSAL = "proposal"
    NEGOTIATION = "negotiation"
    WON = "won"
    LOST = "lost"


class ServiceRequestStatus(str, Enum):
    """Status of a service request."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    PENDING_GUEST = "pending_guest"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class NotificationChannel(str, Enum):
    """Available notification channels."""

    EMAIL = "email"
    SMS = "sms"
    PUSH = "push"
    WEBHOOK = "webhook"


class ConfidenceLevel(str, Enum):
    """Confidence levels for AI decisions."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# Base Models
class TimestampMixin(BaseModel):
    """Mixin for timestamp fields."""

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AgentInput(BaseModel):
    """Base input model for agent execution."""

    session_id: str
    workflow_id: str | None = None
    context: JSONDict = Field(default_factory=dict)
    metadata: JSONDict = Field(default_factory=dict)


class AgentOutput(BaseModel):
    """Base output model for agent execution."""

    success: bool
    result: JSONDict = Field(default_factory=dict)
    actions_taken: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    requires_approval: bool = False
    approval_reason: str | None = None
    next_step: str | None = None
    error: str | None = None
    metadata: JSONDict = Field(default_factory=dict)


class ToolCall(BaseModel):
    """Represents a tool/function call made by an agent."""

    tool_name: str
    arguments: JSONDict
    result: Any | None = None
    error: str | None = None
    executed_at: datetime = Field(default_factory=datetime.utcnow)


class Message(BaseModel):
    """Represents a message in agent conversation."""

    role: str  # "user", "assistant", "system", "tool"
    content: str
    tool_calls: list[ToolCall] | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class WorkflowContext(BaseModel):
    """Context passed between workflow nodes."""

    workflow_id: str
    session_id: str
    current_node: str
    previous_nodes: list[str] = Field(default_factory=list)
    data: JSONDict = Field(default_factory=dict)
    metadata: JSONDict = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ApprovalRequest(BaseModel):
    """Request for human approval."""

    approval_id: str
    action: str
    description: str
    context: JSONDict
    priority: Priority = Priority.MEDIUM
    requester_agent: str
    workflow_id: str | None = None
    timeout_seconds: int = 3600
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: datetime | None = None


class ApprovalResponse(BaseModel):
    """Response to an approval request."""

    approval_id: str
    status: ApprovalStatus
    approved_by: str | None = None
    comments: str | None = None
    responded_at: datetime = Field(default_factory=datetime.utcnow)
