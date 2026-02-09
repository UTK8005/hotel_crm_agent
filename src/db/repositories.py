"""
Repository pattern implementation for database operations.
Provides clean data access layer with async support.
"""

from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import uuid4

from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import DuplicateRecordError, RecordNotFoundError
from src.db.models import (
    AgentExecution,
    ApprovalRequest,
    AuditLog,
    Booking,
    Conversation,
    ConversationMessage,
    Guest,
    Lead,
    LeadActivity,
    ServiceRequest,
    WorkflowExecution,
)

T = TypeVar("T")


class BaseRepository(Generic[T]):
    """Base repository with common CRUD operations."""

    model: type[T]

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, id: str) -> T | None:
        """Get record by ID."""
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_or_raise(self, id: str) -> T:
        """Get record by ID or raise RecordNotFoundError."""
        record = await self.get_by_id(id)
        if not record:
            raise RecordNotFoundError(self.model.__name__, id)
        return record

    async def get_all(
        self,
        limit: int = 100,
        offset: int = 0,
        order_by: str = "created_at",
        descending: bool = True,
    ) -> list[T]:
        """Get all records with pagination."""
        order_col = getattr(self.model, order_by)
        if descending:
            order_col = order_col.desc()

        result = await self.session.execute(
            select(self.model).order_by(order_col).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def create(self, **kwargs) -> T:
        """Create a new record."""
        if "id" not in kwargs:
            kwargs["id"] = str(uuid4())
        record = self.model(**kwargs)
        self.session.add(record)
        await self.session.flush()
        await self.session.refresh(record)
        return record

    async def update(self, id: str, **kwargs) -> T:
        """Update a record by ID."""
        kwargs["updated_at"] = datetime.utcnow()
        await self.session.execute(
            update(self.model).where(self.model.id == id).values(**kwargs)
        )
        return await self.get_by_id_or_raise(id)

    async def delete(self, id: str) -> bool:
        """Delete a record by ID."""
        result = await self.session.execute(
            delete(self.model).where(self.model.id == id)
        )
        return result.rowcount > 0

    async def count(self, **filters) -> int:
        """Count records matching filters."""
        query = select(func.count()).select_from(self.model)
        for key, value in filters.items():
            query = query.where(getattr(self.model, key) == value)
        result = await self.session.execute(query)
        return result.scalar() or 0

    async def exists(self, **filters) -> bool:
        """Check if a record exists matching filters."""
        query = select(self.model.id).limit(1)
        for key, value in filters.items():
            query = query.where(getattr(self.model, key) == value)
        result = await self.session.execute(query)
        return result.scalar_one_or_none() is not None


class GuestRepository(BaseRepository[Guest]):
    """Repository for Guest operations."""

    model = Guest

    async def get_by_email(self, email: str) -> Guest | None:
        """Get guest by email."""
        result = await self.session.execute(
            select(Guest).where(Guest.email == email)
        )
        return result.scalar_one_or_none()

    async def get_by_external_id(self, external_id: str) -> Guest | None:
        """Get guest by external ID."""
        result = await self.session.execute(
            select(Guest).where(Guest.external_id == external_id)
        )
        return result.scalar_one_or_none()

    async def get_vip_guests(self, limit: int = 100) -> list[Guest]:
        """Get VIP guests."""
        result = await self.session.execute(
            select(Guest)
            .where(Guest.is_vip == True)
            .order_by(Guest.total_spend.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def search(
        self,
        query: str,
        limit: int = 20,
    ) -> list[Guest]:
        """Search guests by name or email."""
        search_term = f"%{query}%"
        result = await self.session.execute(
            select(Guest)
            .where(
                (Guest.first_name.ilike(search_term))
                | (Guest.last_name.ilike(search_term))
                | (Guest.email.ilike(search_term))
            )
            .limit(limit)
        )
        return list(result.scalars().all())

    async def update_loyalty(
        self,
        guest_id: str,
        points_delta: int = 0,
        spend_delta: float = 0.0,
    ) -> Guest:
        """Update guest loyalty metrics."""
        guest = await self.get_by_id_or_raise(guest_id)
        await self.session.execute(
            update(Guest)
            .where(Guest.id == guest_id)
            .values(
                loyalty_points=Guest.loyalty_points + points_delta,
                total_spend=Guest.total_spend + spend_delta,
                updated_at=datetime.utcnow(),
            )
        )
        await self.session.refresh(guest)
        return guest


class BookingRepository(BaseRepository[Booking]):
    """Repository for Booking operations."""

    model = Booking

    async def get_by_confirmation(self, confirmation_number: str) -> Booking | None:
        """Get booking by confirmation number."""
        result = await self.session.execute(
            select(Booking).where(Booking.confirmation_number == confirmation_number)
        )
        return result.scalar_one_or_none()

    async def get_by_guest(
        self,
        guest_id: str,
        status: str | None = None,
        limit: int = 100,
    ) -> list[Booking]:
        """Get bookings for a guest."""
        query = select(Booking).where(Booking.guest_id == guest_id)
        if status:
            query = query.where(Booking.status == status)
        query = query.order_by(Booking.check_in_date.desc()).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_upcoming_check_ins(
        self,
        days_ahead: int = 7,
        limit: int = 100,
    ) -> list[Booking]:
        """Get upcoming check-ins within specified days."""
        now = datetime.utcnow()
        future = datetime.utcnow().replace(day=now.day + days_ahead)
        result = await self.session.execute(
            select(Booking)
            .where(
                and_(
                    Booking.status == "confirmed",
                    Booking.check_in_date >= now,
                    Booking.check_in_date <= future,
                )
            )
            .order_by(Booking.check_in_date.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_current_stays(self, limit: int = 100) -> list[Booking]:
        """Get current in-house guests."""
        now = datetime.utcnow()
        result = await self.session.execute(
            select(Booking)
            .where(
                and_(
                    Booking.status == "checked_in",
                    Booking.check_in_date <= now,
                    Booking.check_out_date >= now,
                )
            )
            .order_by(Booking.check_out_date.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def update_status(
        self,
        booking_id: str,
        status: str,
        **extra_fields,
    ) -> Booking:
        """Update booking status with additional fields."""
        fields = {"status": status, "updated_at": datetime.utcnow(), **extra_fields}
        await self.session.execute(
            update(Booking).where(Booking.id == booking_id).values(**fields)
        )
        return await self.get_by_id_or_raise(booking_id)


class LeadRepository(BaseRepository[Lead]):
    """Repository for Lead operations."""

    model = Lead

    async def get_by_email(self, email: str) -> Lead | None:
        """Get lead by email."""
        result = await self.session.execute(select(Lead).where(Lead.email == email))
        return result.scalar_one_or_none()

    async def get_unassigned(self, limit: int = 50) -> list[Lead]:
        """Get unassigned leads ordered by score."""
        result = await self.session.execute(
            select(Lead)
            .where(
                and_(
                    Lead.assigned_to.is_(None),
                    Lead.status.in_(["new", "contacted"]),
                )
            )
            .order_by(Lead.score.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_for_followup(
        self,
        limit: int = 50,
    ) -> list[Lead]:
        """Get leads due for follow-up."""
        now = datetime.utcnow()
        result = await self.session.execute(
            select(Lead)
            .where(
                and_(
                    Lead.next_followup_at <= now,
                    Lead.status.in_(["contacted", "qualified", "proposal"]),
                )
            )
            .order_by(Lead.next_followup_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def update_score(self, lead_id: str, score_delta: int) -> Lead:
        """Update lead score."""
        await self.session.execute(
            update(Lead)
            .where(Lead.id == lead_id)
            .values(
                score=Lead.score + score_delta,
                updated_at=datetime.utcnow(),
            )
        )
        return await self.get_by_id_or_raise(lead_id)

    async def assign(
        self,
        lead_id: str,
        assigned_to: str,
    ) -> Lead:
        """Assign lead to a user."""
        return await self.update(
            lead_id,
            assigned_to=assigned_to,
            assigned_at=datetime.utcnow(),
        )


class LeadActivityRepository(BaseRepository[LeadActivity]):
    """Repository for LeadActivity operations."""

    model = LeadActivity

    async def get_by_lead(
        self,
        lead_id: str,
        limit: int = 50,
    ) -> list[LeadActivity]:
        """Get activities for a lead."""
        result = await self.session.execute(
            select(LeadActivity)
            .where(LeadActivity.lead_id == lead_id)
            .order_by(LeadActivity.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


class ServiceRequestRepository(BaseRepository[ServiceRequest]):
    """Repository for ServiceRequest operations."""

    model = ServiceRequest

    async def get_open_requests(
        self,
        category: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[ServiceRequest]:
        """Get open service requests."""
        query = select(ServiceRequest).where(
            ServiceRequest.status.in_(["open", "in_progress"])
        )
        if category:
            query = query.where(ServiceRequest.category == category)
        if priority:
            query = query.where(ServiceRequest.priority == priority)
        query = query.order_by(ServiceRequest.created_at.asc()).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_guest(
        self,
        guest_id: str,
        limit: int = 50,
    ) -> list[ServiceRequest]:
        """Get service requests for a guest."""
        result = await self.session.execute(
            select(ServiceRequest)
            .where(ServiceRequest.guest_id == guest_id)
            .order_by(ServiceRequest.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_escalated(self, limit: int = 50) -> list[ServiceRequest]:
        """Get escalated service requests."""
        result = await self.session.execute(
            select(ServiceRequest)
            .where(
                and_(
                    ServiceRequest.escalated == True,
                    ServiceRequest.status.in_(["open", "in_progress", "escalated"]),
                )
            )
            .order_by(ServiceRequest.escalated_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def escalate(
        self,
        request_id: str,
        reason: str,
    ) -> ServiceRequest:
        """Escalate a service request."""
        return await self.update(
            request_id,
            escalated=True,
            escalated_at=datetime.utcnow(),
            escalation_reason=reason,
            status="escalated",
        )


class ConversationRepository(BaseRepository[Conversation]):
    """Repository for Conversation operations."""

    model = Conversation

    async def get_by_guest(
        self,
        guest_id: str,
        status: str | None = None,
        limit: int = 50,
    ) -> list[Conversation]:
        """Get conversations for a guest."""
        query = select(Conversation).where(Conversation.guest_id == guest_id)
        if status:
            query = query.where(Conversation.status == status)
        query = query.order_by(Conversation.updated_at.desc()).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_requiring_human(self, limit: int = 50) -> list[Conversation]:
        """Get conversations requiring human intervention."""
        result = await self.session.execute(
            select(Conversation)
            .where(
                and_(
                    Conversation.requires_human == True,
                    Conversation.status == "active",
                )
            )
            .order_by(Conversation.updated_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())


class ConversationMessageRepository(BaseRepository[ConversationMessage]):
    """Repository for ConversationMessage operations."""

    model = ConversationMessage

    async def get_by_conversation(
        self,
        conversation_id: str,
        limit: int = 100,
    ) -> list[ConversationMessage]:
        """Get messages for a conversation."""
        result = await self.session.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())


class WorkflowExecutionRepository(BaseRepository[WorkflowExecution]):
    """Repository for WorkflowExecution operations."""

    model = WorkflowExecution

    async def get_active(self, limit: int = 100) -> list[WorkflowExecution]:
        """Get active workflow executions."""
        result = await self.session.execute(
            select(WorkflowExecution)
            .where(WorkflowExecution.status.in_(["pending", "running", "paused"]))
            .order_by(WorkflowExecution.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_entity(
        self,
        entity_type: str,
        entity_id: str,
    ) -> list[WorkflowExecution]:
        """Get workflows for an entity."""
        result = await self.session.execute(
            select(WorkflowExecution)
            .where(
                and_(
                    WorkflowExecution.entity_type == entity_type,
                    WorkflowExecution.entity_id == entity_id,
                )
            )
            .order_by(WorkflowExecution.created_at.desc())
        )
        return list(result.scalars().all())


class AgentExecutionRepository(BaseRepository[AgentExecution]):
    """Repository for AgentExecution operations."""

    model = AgentExecution

    async def get_by_workflow(
        self,
        workflow_id: str,
    ) -> list[AgentExecution]:
        """Get agent executions for a workflow."""
        result = await self.session.execute(
            select(AgentExecution)
            .where(AgentExecution.workflow_id == workflow_id)
            .order_by(AgentExecution.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_recent(
        self,
        agent_type: str | None = None,
        limit: int = 100,
    ) -> list[AgentExecution]:
        """Get recent agent executions."""
        query = select(AgentExecution)
        if agent_type:
            query = query.where(AgentExecution.agent_type == agent_type)
        query = query.order_by(AgentExecution.created_at.desc()).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())


class ApprovalRequestRepository(BaseRepository[ApprovalRequest]):
    """Repository for ApprovalRequest operations."""

    model = ApprovalRequest

    async def get_pending(self, limit: int = 50) -> list[ApprovalRequest]:
        """Get pending approval requests."""
        now = datetime.utcnow()
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at > now,
                )
            )
            .order_by(ApprovalRequest.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_expired(self, limit: int = 100) -> list[ApprovalRequest]:
        """Get expired approval requests."""
        now = datetime.utcnow()
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(
                and_(
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at <= now,
                )
            )
            .limit(limit)
        )
        return list(result.scalars().all())

    async def approve(
        self,
        approval_id: str,
        responded_by: str,
        comments: str | None = None,
    ) -> ApprovalRequest:
        """Approve a request."""
        return await self.update(
            approval_id,
            status="approved",
            responded_by=responded_by,
            responded_at=datetime.utcnow(),
            response_comments=comments,
        )

    async def deny(
        self,
        approval_id: str,
        responded_by: str,
        comments: str | None = None,
    ) -> ApprovalRequest:
        """Deny a request."""
        return await self.update(
            approval_id,
            status="denied",
            responded_by=responded_by,
            responded_at=datetime.utcnow(),
            response_comments=comments,
        )


class AuditLogRepository(BaseRepository[AuditLog]):
    """Repository for AuditLog operations."""

    model = AuditLog

    async def log(
        self,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        outcome: str = "success",
        workflow_id: str | None = None,
        session_id: str | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """Create an audit log entry."""
        return await self.create(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            outcome=outcome,
            workflow_id=workflow_id,
            session_id=session_id,
            ip_address=ip_address,
        )

    async def get_by_resource(
        self,
        resource_type: str,
        resource_id: str,
        limit: int = 100,
    ) -> list[AuditLog]:
        """Get audit logs for a resource."""
        result = await self.session.execute(
            select(AuditLog)
            .where(
                and_(
                    AuditLog.resource_type == resource_type,
                    AuditLog.resource_id == resource_id,
                )
            )
            .order_by(AuditLog.timestamp.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_actor(
        self,
        actor_type: str,
        actor_id: str,
        limit: int = 100,
    ) -> list[AuditLog]:
        """Get audit logs by actor."""
        result = await self.session.execute(
            select(AuditLog)
            .where(
                and_(
                    AuditLog.actor_type == actor_type,
                    AuditLog.actor_id == actor_id,
                )
            )
            .order_by(AuditLog.timestamp.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
