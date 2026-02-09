"""
Custom exception hierarchy for the hotel CRM agentic system.
Provides structured error handling across all components.
"""

from typing import Any


class HotelCRMError(Exception):
    """Base exception for all hotel CRM errors."""

    def __init__(
        self,
        message: str,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code or "HOTEL_CRM_ERROR"
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for API responses."""
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


# Agent Errors
class AgentError(HotelCRMError):
    """Base exception for agent-related errors."""

    def __init__(self, message: str, agent_id: str | None = None, **kwargs):
        super().__init__(message, **kwargs)
        self.agent_id = agent_id
        if agent_id:
            self.details["agent_id"] = agent_id


class AgentExecutionError(AgentError):
    """Raised when an agent fails during execution."""

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="AGENT_EXECUTION_ERROR", **kwargs)


class AgentTimeoutError(AgentError):
    """Raised when an agent execution times out."""

    def __init__(self, message: str = "Agent execution timed out", **kwargs):
        super().__init__(message, code="AGENT_TIMEOUT_ERROR", **kwargs)


class AgentNotFoundError(AgentError):
    """Raised when a requested agent is not found."""

    def __init__(self, agent_id: str, **kwargs):
        super().__init__(
            f"Agent not found: {agent_id}",
            code="AGENT_NOT_FOUND",
            agent_id=agent_id,
            **kwargs,
        )


# LLM Errors
class LLMError(HotelCRMError):
    """Base exception for LLM-related errors."""

    pass


class LLMConnectionError(LLMError):
    """Raised when unable to connect to LLM provider."""

    def __init__(self, message: str = "Failed to connect to LLM provider", **kwargs):
        super().__init__(message, code="LLM_CONNECTION_ERROR", **kwargs)


class LLMRateLimitError(LLMError):
    """Raised when LLM rate limit is exceeded."""

    def __init__(self, retry_after: int | None = None, **kwargs):
        message = "LLM rate limit exceeded"
        if retry_after:
            message += f", retry after {retry_after} seconds"
        super().__init__(message, code="LLM_RATE_LIMIT_ERROR", **kwargs)
        self.retry_after = retry_after


class LLMResponseError(LLMError):
    """Raised when LLM returns an invalid response."""

    def __init__(self, message: str = "Invalid LLM response", **kwargs):
        super().__init__(message, code="LLM_RESPONSE_ERROR", **kwargs)


# Guardrail Errors
class GuardrailError(HotelCRMError):
    """Base exception for guardrail violations."""

    pass


class InputValidationError(GuardrailError):
    """Raised when input validation fails."""

    def __init__(self, message: str, field: str | None = None, **kwargs):
        super().__init__(message, code="INPUT_VALIDATION_ERROR", **kwargs)
        if field:
            self.details["field"] = field


class OutputValidationError(GuardrailError):
    """Raised when output validation fails."""

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="OUTPUT_VALIDATION_ERROR", **kwargs)


class ActionLimitError(GuardrailError):
    """Raised when action limit is exceeded."""

    def __init__(self, action: str, limit: int, **kwargs):
        super().__init__(
            f"Action limit exceeded for '{action}': limit is {limit}",
            code="ACTION_LIMIT_ERROR",
            **kwargs,
        )
        self.details["action"] = action
        self.details["limit"] = limit


class PIIDetectedError(GuardrailError):
    """Raised when PII is detected in content."""

    def __init__(self, pii_types: list[str], **kwargs):
        super().__init__(
            f"PII detected in content: {', '.join(pii_types)}",
            code="PII_DETECTED_ERROR",
            **kwargs,
        )
        self.details["pii_types"] = pii_types


class ContentFilterError(GuardrailError):
    """Raised when content fails safety filters."""

    def __init__(self, reason: str, **kwargs):
        super().__init__(
            f"Content blocked by safety filter: {reason}",
            code="CONTENT_FILTER_ERROR",
            **kwargs,
        )


# HITL Errors
class HITLError(HotelCRMError):
    """Base exception for HITL-related errors."""

    pass


class ApprovalRequiredError(HITLError):
    """Raised when an action requires human approval."""

    def __init__(self, action: str, reason: str, approval_id: str | None = None, **kwargs):
        super().__init__(
            f"Human approval required for action '{action}': {reason}",
            code="APPROVAL_REQUIRED",
            **kwargs,
        )
        self.details["action"] = action
        self.details["reason"] = reason
        if approval_id:
            self.details["approval_id"] = approval_id


class ApprovalTimeoutError(HITLError):
    """Raised when approval request times out."""

    def __init__(self, approval_id: str, **kwargs):
        super().__init__(
            f"Approval request timed out: {approval_id}",
            code="APPROVAL_TIMEOUT",
            **kwargs,
        )
        self.details["approval_id"] = approval_id


class ApprovalDeniedError(HITLError):
    """Raised when approval is denied by human operator."""

    def __init__(self, approval_id: str, reason: str | None = None, **kwargs):
        message = f"Approval denied for request: {approval_id}"
        if reason:
            message += f" - {reason}"
        super().__init__(message, code="APPROVAL_DENIED", **kwargs)
        self.details["approval_id"] = approval_id
        if reason:
            self.details["denial_reason"] = reason


# Workflow Errors
class WorkflowError(HotelCRMError):
    """Base exception for workflow-related errors."""

    def __init__(self, message: str, workflow_id: str | None = None, **kwargs):
        super().__init__(message, **kwargs)
        self.workflow_id = workflow_id
        if workflow_id:
            self.details["workflow_id"] = workflow_id


class WorkflowNotFoundError(WorkflowError):
    """Raised when a workflow is not found."""

    def __init__(self, workflow_id: str, **kwargs):
        super().__init__(
            f"Workflow not found: {workflow_id}",
            code="WORKFLOW_NOT_FOUND",
            workflow_id=workflow_id,
            **kwargs,
        )


class WorkflowStateError(WorkflowError):
    """Raised when workflow is in an invalid state."""

    def __init__(self, message: str, current_state: str | None = None, **kwargs):
        super().__init__(message, code="WORKFLOW_STATE_ERROR", **kwargs)
        if current_state:
            self.details["current_state"] = current_state


# Integration Errors
class IntegrationError(HotelCRMError):
    """Base exception for integration-related errors."""

    def __init__(self, message: str, integration: str | None = None, **kwargs):
        super().__init__(message, **kwargs)
        if integration:
            self.details["integration"] = integration


class CRMIntegrationError(IntegrationError):
    """Raised when CRM integration fails."""

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="CRM_INTEGRATION_ERROR", integration="crm", **kwargs)


class PMSIntegrationError(IntegrationError):
    """Raised when PMS integration fails."""

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="PMS_INTEGRATION_ERROR", integration="pms", **kwargs)


class NotificationError(IntegrationError):
    """Raised when notification sending fails."""

    def __init__(self, message: str, channel: str | None = None, **kwargs):
        super().__init__(message, code="NOTIFICATION_ERROR", **kwargs)
        if channel:
            self.details["channel"] = channel


# Resilience Errors
class CircuitBreakerOpenError(HotelCRMError):
    """Raised when circuit breaker is open."""

    def __init__(self, service: str, **kwargs):
        super().__init__(
            f"Circuit breaker is open for service: {service}",
            code="CIRCUIT_BREAKER_OPEN",
            **kwargs,
        )
        self.details["service"] = service


class RetryExhaustedError(HotelCRMError):
    """Raised when all retry attempts are exhausted."""

    def __init__(self, operation: str, attempts: int, **kwargs):
        super().__init__(
            f"All {attempts} retry attempts exhausted for operation: {operation}",
            code="RETRY_EXHAUSTED",
            **kwargs,
        )
        self.details["operation"] = operation
        self.details["attempts"] = attempts


# Database Errors
class DatabaseError(HotelCRMError):
    """Base exception for database-related errors."""

    pass


class RecordNotFoundError(DatabaseError):
    """Raised when a database record is not found."""

    def __init__(self, entity: str, entity_id: str, **kwargs):
        super().__init__(
            f"{entity} not found with ID: {entity_id}",
            code="RECORD_NOT_FOUND",
            **kwargs,
        )
        self.details["entity"] = entity
        self.details["entity_id"] = entity_id


class DuplicateRecordError(DatabaseError):
    """Raised when attempting to create a duplicate record."""

    def __init__(self, entity: str, **kwargs):
        super().__init__(
            f"Duplicate {entity} record",
            code="DUPLICATE_RECORD",
            **kwargs,
        )
        self.details["entity"] = entity
