"""
Global error handling middleware.
"""

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from src.core.exceptions import (
    AgentError,
    LLMError,
    GuardrailError,
    HITLError,
    WorkflowError,
    IntegrationError,
)

logger = structlog.get_logger(__name__)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """
    Middleware for global error handling.
    """

    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as e:
            return await self.handle_exception(request, e)

    async def handle_exception(self, request: Request, exc: Exception) -> JSONResponse:
        """Handle exceptions and return appropriate JSON responses."""
        request_id = getattr(request.state, "request_id", "unknown")

        # Handle specific exception types
        if isinstance(exc, HTTPException):
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "error": exc.detail,
                    "request_id": request_id,
                },
            )

        if isinstance(exc, GuardrailError):
            logger.warning(
                "Guardrail violation",
                request_id=request_id,
                guardrail_type=exc.guardrail_type,
                error=str(exc),
            )
            return JSONResponse(
                status_code=400,
                content={
                    "error": "Request blocked by guardrails",
                    "guardrail_type": exc.guardrail_type,
                    "details": str(exc),
                    "request_id": request_id,
                },
            )

        if isinstance(exc, HITLError):
            logger.info(
                "HITL required",
                request_id=request_id,
                action_type=exc.action_type,
            )
            return JSONResponse(
                status_code=202,
                content={
                    "status": "pending_approval",
                    "message": "Action requires human approval",
                    "approval_id": exc.approval_id,
                    "request_id": request_id,
                },
            )

        if isinstance(exc, LLMError):
            logger.error(
                "LLM error",
                request_id=request_id,
                error=str(exc),
            )
            return JSONResponse(
                status_code=503,
                content={
                    "error": "AI service temporarily unavailable",
                    "retry_after": 30,
                    "request_id": request_id,
                },
            )

        if isinstance(exc, IntegrationError):
            logger.error(
                "Integration error",
                request_id=request_id,
                integration=exc.integration_name if hasattr(exc, "integration_name") else "unknown",
                error=str(exc),
            )
            return JSONResponse(
                status_code=502,
                content={
                    "error": "External service error",
                    "service": exc.integration_name if hasattr(exc, "integration_name") else "unknown",
                    "request_id": request_id,
                },
            )

        if isinstance(exc, WorkflowError):
            logger.error(
                "Workflow error",
                request_id=request_id,
                workflow_id=exc.workflow_id if hasattr(exc, "workflow_id") else None,
                error=str(exc),
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Workflow execution error",
                    "details": str(exc),
                    "request_id": request_id,
                },
            )

        if isinstance(exc, AgentError):
            logger.error(
                "Agent error",
                request_id=request_id,
                agent_type=exc.agent_type if hasattr(exc, "agent_type") else None,
                error=str(exc),
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "Agent execution error",
                    "details": str(exc),
                    "request_id": request_id,
                },
            )

        # Unhandled exception
        logger.exception(
            "Unhandled exception",
            request_id=request_id,
            error=str(exc),
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "request_id": request_id,
            },
        )
