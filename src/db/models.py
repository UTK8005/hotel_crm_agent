"""
SQLAlchemy database models for the hotel CRM agentic system.
"""

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all models."""

    pass


class TimestampMixin:
    """Mixin for adding timestamp columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


# Guest & Booking Models


class Guest(Base, TimestampMixin):
    """Guest profile model."""

    __tablename__ = "guests"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    external_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)

    # Basic info
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str | None] = mapped_column(String(50))

    # Preferences
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Loyalty
    loyalty_tier: Mapped[str | None] = mapped_column(String(50))
    loyalty_points: Mapped[int] = mapped_column(Integer, default=0)
    total_stays: Mapped[int] = mapped_column(Integer, default=0)
    total_spend: Mapped[float] = mapped_column(Float, default=0.0)

    # Status
    is_vip: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    bookings: Mapped[list["Booking"]] = relationship(back_populates="guest")
    service_requests: Mapped[list["ServiceRequest"]] = relationship(back_populates="guest")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="guest")

    __table_args__ = (Index("ix_guests_email_active", "email", "is_active"),)


class Booking(Base, TimestampMixin):
    """Hotel booking model."""

    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    external_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)

    # Guest reference
    guest_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("guests.id"),
        index=True,
    )

    # Booking details
    confirmation_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    status: Mapped[str] = mapped_column(
        String(50),
        default="pending",
        index=True,
    )

    # Dates
    check_in_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    check_out_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Room details
    room_type: Mapped[str] = mapped_column(String(100))
    room_number: Mapped[str | None] = mapped_column(String(20))
    room_rate: Mapped[float] = mapped_column(Float)

    # Guests
    adults: Mapped[int] = mapped_column(Integer, default=1)
    children: Mapped[int] = mapped_column(Integer, default=0)

    # Financial
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    paid_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(3), default="USD")

    # Special requests
    special_requests: Mapped[str | None] = mapped_column(Text)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Source
    booking_source: Mapped[str | None] = mapped_column(String(100))
    booking_channel: Mapped[str | None] = mapped_column(String(100))

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    guest: Mapped["Guest"] = relationship(back_populates="bookings")
    service_requests: Mapped[list["ServiceRequest"]] = relationship(back_populates="booking")

    __table_args__ = (
        Index("ix_bookings_dates", "check_in_date", "check_out_date"),
        Index("ix_bookings_status_dates", "status", "check_in_date"),
    )


# Lead Management Models


class Lead(Base, TimestampMixin):
    """Sales lead model."""

    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    external_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)

    # Contact info
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str | None] = mapped_column(String(50))
    company: Mapped[str | None] = mapped_column(String(255))
    job_title: Mapped[str | None] = mapped_column(String(100))

    # Lead details
    source: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(50), default="new", index=True)
    score: Mapped[int] = mapped_column(Integer, default=0)
    priority: Mapped[str] = mapped_column(String(20), default="medium")

    # Assignment
    assigned_to: Mapped[str | None] = mapped_column(String(255))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Interest
    interested_in: Mapped[list[str]] = mapped_column(JSON, default=list)
    budget_range: Mapped[str | None] = mapped_column(String(100))
    expected_guests: Mapped[int | None] = mapped_column(Integer)
    expected_dates: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Interaction tracking
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_followup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contact_attempts: Mapped[int] = mapped_column(Integer, default=0)

    # Tags and notes
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    activities: Mapped[list["LeadActivity"]] = relationship(back_populates="lead")

    __table_args__ = (
        Index("ix_leads_status_score", "status", "score"),
        Index("ix_leads_assigned_status", "assigned_to", "status"),
    )


class LeadActivity(Base, TimestampMixin):
    """Lead activity/interaction tracking."""

    __tablename__ = "lead_activities"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    lead_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("leads.id"),
        index=True,
    )

    activity_type: Mapped[str] = mapped_column(String(50))  # email, call, meeting, etc.
    description: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(100))
    performed_by: Mapped[str | None] = mapped_column(String(255))
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationship
    lead: Mapped["Lead"] = relationship(back_populates="activities")


# Service Request Models


class ServiceRequest(Base, TimestampMixin):
    """Guest service request model."""

    __tablename__ = "service_requests"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    # References
    guest_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("guests.id"),
        index=True,
    )
    booking_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("bookings.id"),
        index=True,
    )

    # Request details
    category: Mapped[str] = mapped_column(String(50), index=True)
    subject: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(20), default="medium")

    # Assignment
    assigned_to: Mapped[str | None] = mapped_column(String(255))
    assigned_department: Mapped[str | None] = mapped_column(String(100))
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalation_reason: Mapped[str | None] = mapped_column(Text)

    # Resolution
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[str | None] = mapped_column(String(255))

    # SLA
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    guest: Mapped["Guest"] = relationship(back_populates="service_requests")
    booking: Mapped["Booking"] = relationship(back_populates="service_requests")

    __table_args__ = (Index("ix_service_requests_status_priority", "status", "priority"),)


# Conversation & Communication Models


class Conversation(Base, TimestampMixin):
    """Conversation thread model."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    guest_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("guests.id"),
        index=True,
    )

    channel: Mapped[str] = mapped_column(String(50))  # email, sms, chat
    status: Mapped[str] = mapped_column(String(50), default="active")
    subject: Mapped[str | None] = mapped_column(String(255))

    # Agent handling
    handled_by_agent: Mapped[str | None] = mapped_column(String(100))
    requires_human: Mapped[bool] = mapped_column(Boolean, default=False)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    guest: Mapped["Guest"] = relationship(back_populates="conversations")
    messages: Mapped[list["ConversationMessage"]] = relationship(back_populates="conversation")


class ConversationMessage(Base, TimestampMixin):
    """Individual message in a conversation."""

    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    conversation_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("conversations.id"),
        index=True,
    )

    role: Mapped[str] = mapped_column(String(20))  # guest, agent, system
    content: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(50))

    # AI-specific
    agent_type: Mapped[str | None] = mapped_column(String(100))
    confidence: Mapped[float | None] = mapped_column(Float)
    tokens_used: Mapped[int | None] = mapped_column(Integer)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationship
    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


# Workflow & Agent Models


class WorkflowExecution(Base, TimestampMixin):
    """Workflow execution tracking."""

    __tablename__ = "workflow_executions"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    workflow_type: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(50), default="pending", index=True)
    current_node: Mapped[str | None] = mapped_column(String(100))

    # Context
    input_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # References
    entity_type: Mapped[str | None] = mapped_column(String(50))  # booking, lead, etc.
    entity_id: Mapped[str | None] = mapped_column(String(255))

    # Timing
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Error tracking
    error: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationships
    agent_executions: Mapped[list["AgentExecution"]] = relationship(back_populates="workflow")
    approval_requests: Mapped[list["ApprovalRequest"]] = relationship(back_populates="workflow")


class AgentExecution(Base, TimestampMixin):
    """Individual agent execution tracking."""

    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    workflow_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("workflow_executions.id"),
        index=True,
    )

    agent_type: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(50), default="pending")

    # Input/Output
    input_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Metrics
    confidence: Mapped[float | None] = mapped_column(Float)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    # Tool calls
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    actions_taken: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Error tracking
    error: Mapped[str | None] = mapped_column(Text)

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationship
    workflow: Mapped["WorkflowExecution"] = relationship(back_populates="agent_executions")


class ApprovalRequest(Base, TimestampMixin):
    """HITL approval request model."""

    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    workflow_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("workflow_executions.id"),
        index=True,
    )

    # Request details
    action: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    priority: Mapped[str] = mapped_column(String(20), default="medium")

    # Status
    status: Mapped[str] = mapped_column(String(50), default="pending", index=True)

    # Requester
    requester_agent: Mapped[str] = mapped_column(String(100))

    # Response
    responded_by: Mapped[str | None] = mapped_column(String(255))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_comments: Mapped[str | None] = mapped_column(Text)

    # Timeout
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Metadata
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Relationship
    workflow: Mapped["WorkflowExecution"] = relationship(back_populates="approval_requests")

    __table_args__ = (Index("ix_approval_requests_status_expires", "status", "expires_at"),)


# Audit & Logging Models


class AuditLog(Base):
    """Audit log for tracking all system actions."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )

    # Actor
    actor_type: Mapped[str] = mapped_column(String(50))  # agent, user, system
    actor_id: Mapped[str] = mapped_column(String(255))

    # Action
    action: Mapped[str] = mapped_column(String(100), index=True)
    resource_type: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str | None] = mapped_column(String(255))

    # Details
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outcome: Mapped[str] = mapped_column(String(50))  # success, failure, blocked

    # Context
    workflow_id: Mapped[str | None] = mapped_column(String(255))
    session_id: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(45))

    __table_args__ = (
        Index("ix_audit_logs_actor", "actor_type", "actor_id"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )
