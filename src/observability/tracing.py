"""
Distributed tracing using OpenTelemetry.
"""

from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Generator

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from src.core.config import settings

# Global tracer
_tracer: trace.Tracer | None = None


def configure_tracing() -> None:
    """Configure OpenTelemetry tracing."""
    global _tracer

    # Create resource with service information
    resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "service.version": "0.1.0",
            "deployment.environment": settings.app_env,
        }
    )

    # Create tracer provider
    provider = TracerProvider(resource=resource)

    # Add exporters
    if settings.is_production:
        # OTLP exporter for production (Jaeger, Zipkin, etc.)
        otlp_exporter = OTLPSpanExporter(
            endpoint=settings.otel_exporter_otlp_endpoint,
            insecure=True,
        )
        provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
    else:
        # Console exporter for development
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    # Set global tracer provider
    trace.set_tracer_provider(provider)

    # Get tracer
    _tracer = trace.get_tracer(__name__)


def get_tracer() -> trace.Tracer:
    """Get the configured tracer."""
    global _tracer
    if _tracer is None:
        configure_tracing()
    return _tracer


@contextmanager
def create_span(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, Any] | None = None,
) -> Generator[Span, None, None]:
    """
    Context manager for creating a trace span.

    Args:
        name: Span name
        kind: Span kind (INTERNAL, SERVER, CLIENT, etc.)
        attributes: Optional attributes to add to span

    Yields:
        The created span
    """
    tracer = get_tracer()
    with tracer.start_as_current_span(name, kind=kind) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        try:
            yield span
        except Exception as e:
            span.set_status(Status(StatusCode.ERROR, str(e)))
            span.record_exception(e)
            raise


def trace_function(
    name: str | None = None,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, Any] | None = None,
) -> Callable:
    """
    Decorator for tracing function execution.

    Args:
        name: Optional span name (defaults to function name)
        kind: Span kind
        attributes: Optional static attributes

    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        span_name = name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            with create_span(span_name, kind, attributes) as span:
                # Add function arguments as attributes
                span.set_attribute("function.args_count", len(args))
                span.set_attribute("function.kwargs_count", len(kwargs))
                return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with create_span(span_name, kind, attributes) as span:
                span.set_attribute("function.args_count", len(args))
                span.set_attribute("function.kwargs_count", len(kwargs))
                return func(*args, **kwargs)

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def trace_agent(agent_type: str) -> Callable:
    """
    Decorator for tracing agent execution.

    Args:
        agent_type: Type of agent

    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            with create_span(
                f"agent.{agent_type}",
                SpanKind.INTERNAL,
                {"agent.type": agent_type},
            ) as span:
                # Try to extract common attributes from kwargs
                if "input" in kwargs:
                    input_data = kwargs["input"]
                    if hasattr(input_data, "session_id"):
                        span.set_attribute("session.id", input_data.session_id)
                    if hasattr(input_data, "workflow_id") and input_data.workflow_id:
                        span.set_attribute("workflow.id", input_data.workflow_id)

                try:
                    result = await func(*args, **kwargs)

                    # Add result attributes
                    if hasattr(result, "success"):
                        span.set_attribute("agent.success", result.success)
                    if hasattr(result, "confidence"):
                        span.set_attribute("agent.confidence", result.confidence)
                    if hasattr(result, "actions_taken"):
                        span.set_attribute("agent.actions_count", len(result.actions_taken))

                    return result
                except Exception as e:
                    span.set_attribute("agent.error", str(e))
                    raise

        return wrapper
    return decorator


def trace_llm_call(model: str) -> Callable:
    """
    Decorator for tracing LLM API calls.

    Args:
        model: Model identifier

    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            with create_span(
                "llm.completion",
                SpanKind.CLIENT,
                {"llm.model": model},
            ) as span:
                try:
                    result = await func(*args, **kwargs)

                    # Add usage metrics
                    if hasattr(result, "usage") and result.usage:
                        span.set_attribute("llm.prompt_tokens", result.usage.prompt_tokens)
                        span.set_attribute("llm.completion_tokens", result.usage.completion_tokens)
                        span.set_attribute("llm.total_tokens", result.usage.total_tokens)

                    return result
                except Exception as e:
                    span.set_attribute("llm.error", str(e))
                    raise

        return wrapper
    return decorator


def trace_workflow(workflow_type: str) -> Callable:
    """
    Decorator for tracing workflow execution.

    Args:
        workflow_type: Type of workflow

    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            with create_span(
                f"workflow.{workflow_type}",
                SpanKind.INTERNAL,
                {"workflow.type": workflow_type},
            ) as span:
                if "workflow_id" in kwargs:
                    span.set_attribute("workflow.id", kwargs["workflow_id"])

                try:
                    result = await func(*args, **kwargs)
                    span.set_attribute("workflow.success", True)
                    return result
                except Exception as e:
                    span.set_attribute("workflow.success", False)
                    span.set_attribute("workflow.error", str(e))
                    raise

        return wrapper
    return decorator


def add_span_attribute(key: str, value: Any) -> None:
    """Add an attribute to the current span."""
    span = trace.get_current_span()
    if span.is_recording():
        span.set_attribute(key, value)


def add_span_event(name: str, attributes: dict[str, Any] | None = None) -> None:
    """Add an event to the current span."""
    span = trace.get_current_span()
    if span.is_recording():
        span.add_event(name, attributes=attributes)


def record_exception(exception: Exception) -> None:
    """Record an exception in the current span."""
    span = trace.get_current_span()
    if span.is_recording():
        span.record_exception(exception)
        span.set_status(Status(StatusCode.ERROR, str(exception)))
