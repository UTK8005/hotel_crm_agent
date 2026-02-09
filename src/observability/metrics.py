"""
Prometheus metrics for monitoring the agentic system.
"""

from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from typing import Callable
from functools import wraps

from src.core.config import settings


# Application info
app_info = Info("hotel_crm_app", "Application information")
app_info.info({
    "version": "0.1.0",
    "environment": settings.app_env,
})


# Agent metrics
agent_executions_total = Counter(
    "hotel_crm_agent_executions_total",
    "Total number of agent executions",
    ["agent_type", "status"],
)

agent_execution_duration_seconds = Histogram(
    "hotel_crm_agent_execution_duration_seconds",
    "Agent execution duration in seconds",
    ["agent_type"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)

agent_confidence_score = Histogram(
    "hotel_crm_agent_confidence_score",
    "Agent output confidence scores",
    ["agent_type"],
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

agents_active = Gauge(
    "hotel_crm_agents_active",
    "Number of currently active agents",
    ["agent_type"],
)


# LLM metrics
llm_requests_total = Counter(
    "hotel_crm_llm_requests_total",
    "Total number of LLM requests",
    ["model", "status"],
)

llm_tokens_total = Counter(
    "hotel_crm_llm_tokens_total",
    "Total number of LLM tokens used",
    ["model", "type"],  # type: prompt, completion
)

llm_request_duration_seconds = Histogram(
    "hotel_crm_llm_request_duration_seconds",
    "LLM request duration in seconds",
    ["model"],
    buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0),
)

llm_cost_dollars = Counter(
    "hotel_crm_llm_cost_dollars",
    "Estimated LLM cost in dollars",
    ["model"],
)


# Workflow metrics
workflow_executions_total = Counter(
    "hotel_crm_workflow_executions_total",
    "Total number of workflow executions",
    ["workflow_type", "status"],
)

workflow_duration_seconds = Histogram(
    "hotel_crm_workflow_duration_seconds",
    "Workflow execution duration in seconds",
    ["workflow_type"],
    buckets=(1.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0),
)

workflows_active = Gauge(
    "hotel_crm_workflows_active",
    "Number of currently active workflows",
    ["workflow_type"],
)


# HITL metrics
hitl_approvals_total = Counter(
    "hotel_crm_hitl_approvals_total",
    "Total number of HITL approval requests",
    ["action", "status"],  # status: pending, approved, denied, expired
)

hitl_approval_duration_seconds = Histogram(
    "hotel_crm_hitl_approval_duration_seconds",
    "Time to human approval in seconds",
    ["action"],
    buckets=(60.0, 300.0, 600.0, 1800.0, 3600.0, 7200.0),
)

hitl_pending_approvals = Gauge(
    "hotel_crm_hitl_pending_approvals",
    "Number of pending approval requests",
)


# Guardrail metrics
guardrail_checks_total = Counter(
    "hotel_crm_guardrail_checks_total",
    "Total number of guardrail checks",
    ["guardrail_type", "result"],  # result: passed, failed
)

guardrail_pii_detections_total = Counter(
    "hotel_crm_guardrail_pii_detections_total",
    "Total number of PII detections",
    ["pii_type"],
)

rate_limit_hits_total = Counter(
    "hotel_crm_rate_limit_hits_total",
    "Total number of rate limit hits",
    ["key", "limit_type"],
)


# Integration metrics
integration_requests_total = Counter(
    "hotel_crm_integration_requests_total",
    "Total number of integration requests",
    ["integration", "operation", "status"],
)

integration_request_duration_seconds = Histogram(
    "hotel_crm_integration_request_duration_seconds",
    "Integration request duration in seconds",
    ["integration", "operation"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

circuit_breaker_state = Gauge(
    "hotel_crm_circuit_breaker_state",
    "Circuit breaker state (0=closed, 1=open, 2=half-open)",
    ["service"],
)


# Business metrics
bookings_processed_total = Counter(
    "hotel_crm_bookings_processed_total",
    "Total number of bookings processed",
    ["status", "source"],
)

leads_processed_total = Counter(
    "hotel_crm_leads_processed_total",
    "Total number of leads processed",
    ["status", "source"],
)

service_requests_total = Counter(
    "hotel_crm_service_requests_total",
    "Total number of service requests",
    ["category", "status"],
)

guest_communications_total = Counter(
    "hotel_crm_guest_communications_total",
    "Total number of guest communications",
    ["channel", "direction"],  # direction: inbound, outbound
)


class MetricsRecorder:
    """Helper class for recording metrics."""

    @staticmethod
    def record_agent_execution(
        agent_type: str,
        success: bool,
        duration_seconds: float,
        confidence: float | None = None,
    ) -> None:
        """Record agent execution metrics."""
        status = "success" if success else "failure"
        agent_executions_total.labels(agent_type=agent_type, status=status).inc()
        agent_execution_duration_seconds.labels(agent_type=agent_type).observe(duration_seconds)
        if confidence is not None:
            agent_confidence_score.labels(agent_type=agent_type).observe(confidence)

    @staticmethod
    def record_llm_request(
        model: str,
        success: bool,
        duration_seconds: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost: float = 0.0,
    ) -> None:
        """Record LLM request metrics."""
        status = "success" if success else "failure"
        llm_requests_total.labels(model=model, status=status).inc()
        llm_request_duration_seconds.labels(model=model).observe(duration_seconds)
        if prompt_tokens:
            llm_tokens_total.labels(model=model, type="prompt").inc(prompt_tokens)
        if completion_tokens:
            llm_tokens_total.labels(model=model, type="completion").inc(completion_tokens)
        if cost:
            llm_cost_dollars.labels(model=model).inc(cost)

    @staticmethod
    def record_workflow_execution(
        workflow_type: str,
        status: str,
        duration_seconds: float,
    ) -> None:
        """Record workflow execution metrics."""
        workflow_executions_total.labels(workflow_type=workflow_type, status=status).inc()
        workflow_duration_seconds.labels(workflow_type=workflow_type).observe(duration_seconds)

    @staticmethod
    def record_hitl_approval(
        action: str,
        status: str,
        duration_seconds: float | None = None,
    ) -> None:
        """Record HITL approval metrics."""
        hitl_approvals_total.labels(action=action, status=status).inc()
        if duration_seconds is not None:
            hitl_approval_duration_seconds.labels(action=action).observe(duration_seconds)

    @staticmethod
    def record_guardrail_check(
        guardrail_type: str,
        passed: bool,
    ) -> None:
        """Record guardrail check result."""
        result = "passed" if passed else "failed"
        guardrail_checks_total.labels(guardrail_type=guardrail_type, result=result).inc()

    @staticmethod
    def record_pii_detection(pii_type: str) -> None:
        """Record PII detection."""
        guardrail_pii_detections_total.labels(pii_type=pii_type).inc()

    @staticmethod
    def record_integration_request(
        integration: str,
        operation: str,
        success: bool,
        duration_seconds: float,
    ) -> None:
        """Record integration request metrics."""
        status = "success" if success else "failure"
        integration_requests_total.labels(
            integration=integration,
            operation=operation,
            status=status,
        ).inc()
        integration_request_duration_seconds.labels(
            integration=integration,
            operation=operation,
        ).observe(duration_seconds)


def track_time(metric: Histogram, labels: dict[str, str] | None = None) -> Callable:
    """Decorator to track function execution time."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            import time
            start = time.perf_counter()
            try:
                return await func(*args, **kwargs)
            finally:
                duration = time.perf_counter() - start
                if labels:
                    metric.labels(**labels).observe(duration)
                else:
                    metric.observe(duration)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            import time
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                duration = time.perf_counter() - start
                if labels:
                    metric.labels(**labels).observe(duration)
                else:
                    metric.observe(duration)

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def get_metrics() -> bytes:
    """Get current metrics in Prometheus format."""
    return generate_latest()


def get_metrics_content_type() -> str:
    """Get content type for metrics endpoint."""
    return CONTENT_TYPE_LATEST


# Global metrics recorder instance
metrics = MetricsRecorder()
