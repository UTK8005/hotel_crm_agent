"""
Resilience module - Circuit breakers, retry logic, fallbacks, and timeouts.
"""

from src.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerRegistry,
    CircuitState,
    CircuitStats,
    circuit_breaker,
    circuit_breaker_registry,
)
from src.resilience.fallback import (
    FallbackChain,
    FallbackResult,
    GracefulDegradation,
    degradation_manager,
    with_fallback,
)
from src.resilience.retry import (
    RetryConfig,
    RetryHandler,
    retry,
    retry_with_tenacity,
)
from src.resilience.timeout import (
    AdaptiveTimeout,
    TimeoutError,
    TimeoutManager,
    timeout,
    timeout_context,
    timeout_manager,
    with_timeout,
)

__all__ = [
    # Circuit breaker
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitBreakerRegistry",
    "CircuitState",
    "CircuitStats",
    "circuit_breaker",
    "circuit_breaker_registry",
    # Retry
    "RetryConfig",
    "RetryHandler",
    "retry",
    "retry_with_tenacity",
    # Fallback
    "FallbackChain",
    "FallbackResult",
    "GracefulDegradation",
    "degradation_manager",
    "with_fallback",
    # Timeout
    "TimeoutError",
    "TimeoutManager",
    "AdaptiveTimeout",
    "timeout",
    "timeout_context",
    "timeout_manager",
    "with_timeout",
]
