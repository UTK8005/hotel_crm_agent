"""
Circuit breaker pattern implementation for preventing cascade failures.
"""

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
from threading import Lock
from typing import Any, Callable, TypeVar

import structlog

from src.core.constants import (
    CIRCUIT_BREAKER_FAILURE_THRESHOLD,
    CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS,
    CIRCUIT_BREAKER_RECOVERY_TIMEOUT,
)
from src.core.exceptions import CircuitBreakerOpenError
from src.observability.metrics import circuit_breaker_state

logger = structlog.get_logger(__name__)

T = TypeVar("T")


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = 0  # Normal operation
    OPEN = 1  # Failing, rejecting calls
    HALF_OPEN = 2  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker."""

    failure_threshold: int = CIRCUIT_BREAKER_FAILURE_THRESHOLD
    recovery_timeout: float = CIRCUIT_BREAKER_RECOVERY_TIMEOUT
    half_open_max_calls: int = CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS
    excluded_exceptions: tuple[type[Exception], ...] = ()


@dataclass
class CircuitStats:
    """Statistics for circuit breaker."""

    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    consecutive_failures: int = 0
    last_failure_time: float | None = None
    last_success_time: float | None = None


class CircuitBreaker:
    """
    Circuit breaker implementation.

    Prevents cascade failures by opening the circuit when failures exceed threshold.
    """

    def __init__(
        self,
        name: str,
        config: CircuitBreakerConfig | None = None,
    ):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._stats = CircuitStats()
        self._half_open_calls = 0
        self._lock = Lock()
        self._opened_at: float | None = None

    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        with self._lock:
            return self._get_state()

    def _get_state(self) -> CircuitState:
        """Internal state getter (must be called with lock held)."""
        if self._state == CircuitState.OPEN:
            # Check if recovery timeout has passed
            if (
                self._opened_at
                and time.time() - self._opened_at >= self.config.recovery_timeout
            ):
                self._transition_to(CircuitState.HALF_OPEN)
        return self._state

    def _transition_to(self, new_state: CircuitState) -> None:
        """Transition to a new state."""
        old_state = self._state
        self._state = new_state

        logger.info(
            "Circuit breaker state changed",
            circuit=self.name,
            old_state=old_state.name,
            new_state=new_state.name,
        )

        # Update metrics
        circuit_breaker_state.labels(service=self.name).set(new_state.value)

        if new_state == CircuitState.OPEN:
            self._opened_at = time.time()
        elif new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0
        elif new_state == CircuitState.CLOSED:
            self._stats.consecutive_failures = 0

    def record_success(self) -> None:
        """Record a successful call."""
        with self._lock:
            self._stats.total_calls += 1
            self._stats.successful_calls += 1
            self._stats.consecutive_failures = 0
            self._stats.last_success_time = time.time()

            if self._state == CircuitState.HALF_OPEN:
                self._half_open_calls += 1
                if self._half_open_calls >= self.config.half_open_max_calls:
                    self._transition_to(CircuitState.CLOSED)

    def record_failure(self, exception: Exception | None = None) -> None:
        """Record a failed call."""
        # Check if exception is excluded
        if exception and isinstance(exception, self.config.excluded_exceptions):
            return

        with self._lock:
            self._stats.total_calls += 1
            self._stats.failed_calls += 1
            self._stats.consecutive_failures += 1
            self._stats.last_failure_time = time.time()

            if self._state == CircuitState.HALF_OPEN:
                # Any failure in half-open immediately opens
                self._transition_to(CircuitState.OPEN)
            elif self._state == CircuitState.CLOSED:
                if self._stats.consecutive_failures >= self.config.failure_threshold:
                    self._transition_to(CircuitState.OPEN)

    def can_execute(self) -> bool:
        """Check if a call can be executed."""
        with self._lock:
            current_state = self._get_state()

            if current_state == CircuitState.CLOSED:
                return True
            elif current_state == CircuitState.OPEN:
                return False
            elif current_state == CircuitState.HALF_OPEN:
                return self._half_open_calls < self.config.half_open_max_calls

        return False

    def execute(self, func: Callable[[], T]) -> T:
        """
        Execute a function with circuit breaker protection.

        Args:
            func: Function to execute

        Returns:
            Function result

        Raises:
            CircuitBreakerOpenError: If circuit is open
        """
        if not self.can_execute():
            raise CircuitBreakerOpenError(self.name)

        try:
            result = func()
            self.record_success()
            return result
        except Exception as e:
            self.record_failure(e)
            raise

    async def execute_async(self, func: Callable[[], Any]) -> Any:
        """
        Execute an async function with circuit breaker protection.

        Args:
            func: Async function to execute

        Returns:
            Function result

        Raises:
            CircuitBreakerOpenError: If circuit is open
        """
        if not self.can_execute():
            raise CircuitBreakerOpenError(self.name)

        try:
            result = await func()
            self.record_success()
            return result
        except Exception as e:
            self.record_failure(e)
            raise

    def get_stats(self) -> dict[str, Any]:
        """Get circuit breaker statistics."""
        with self._lock:
            return {
                "name": self.name,
                "state": self._get_state().name,
                "total_calls": self._stats.total_calls,
                "successful_calls": self._stats.successful_calls,
                "failed_calls": self._stats.failed_calls,
                "consecutive_failures": self._stats.consecutive_failures,
                "failure_rate": (
                    self._stats.failed_calls / self._stats.total_calls
                    if self._stats.total_calls > 0
                    else 0
                ),
            }

    def reset(self) -> None:
        """Reset circuit breaker to initial state."""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._stats = CircuitStats()
            self._half_open_calls = 0
            self._opened_at = None
            circuit_breaker_state.labels(service=self.name).set(0)


class CircuitBreakerRegistry:
    """Registry for managing multiple circuit breakers."""

    _instance: "CircuitBreakerRegistry | None" = None
    _breakers: dict[str, CircuitBreaker] = {}
    _lock = Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_or_create(
        self,
        name: str,
        config: CircuitBreakerConfig | None = None,
    ) -> CircuitBreaker:
        """Get or create a circuit breaker."""
        with self._lock:
            if name not in self._breakers:
                self._breakers[name] = CircuitBreaker(name, config)
            return self._breakers[name]

    def get(self, name: str) -> CircuitBreaker | None:
        """Get a circuit breaker by name."""
        return self._breakers.get(name)

    def get_all_stats(self) -> dict[str, dict[str, Any]]:
        """Get stats for all circuit breakers."""
        return {name: cb.get_stats() for name, cb in self._breakers.items()}

    def reset_all(self) -> None:
        """Reset all circuit breakers."""
        for cb in self._breakers.values():
            cb.reset()


def circuit_breaker(
    name: str,
    config: CircuitBreakerConfig | None = None,
) -> Callable:
    """
    Decorator for applying circuit breaker to a function.

    Args:
        name: Circuit breaker name
        config: Optional configuration

    Returns:
        Decorated function
    """
    registry = CircuitBreakerRegistry()
    cb = registry.get_or_create(name, config)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await cb.execute_async(lambda: func(*args, **kwargs))

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return cb.execute(lambda: func(*args, **kwargs))

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


# Global registry instance
circuit_breaker_registry = CircuitBreakerRegistry()
