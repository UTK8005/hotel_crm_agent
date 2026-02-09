"""
Timeout handling for operations with configurable timeouts.
"""

import asyncio
import signal
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, TypeVar

import structlog

from src.core.exceptions import AgentTimeoutError

logger = structlog.get_logger(__name__)

T = TypeVar("T")


class TimeoutError(AgentTimeoutError):
    """Timeout error for operations."""

    def __init__(
        self,
        operation: str,
        timeout_seconds: float,
        **kwargs,
    ):
        super().__init__(
            f"Operation '{operation}' timed out after {timeout_seconds} seconds",
            **kwargs,
        )
        self.operation = operation
        self.timeout_seconds = timeout_seconds


@contextmanager
def timeout_context(
    seconds: float,
    operation: str = "operation",
):
    """
    Context manager for timeout on synchronous operations.

    Note: Only works on Unix systems with signal support.

    Args:
        seconds: Timeout in seconds
        operation: Operation name for error messages

    Yields:
        None

    Raises:
        TimeoutError: If operation times out
    """

    def timeout_handler(signum, frame):
        raise TimeoutError(operation, seconds)

    # Set the signal handler
    original_handler = signal.signal(signal.SIGALRM, timeout_handler)

    try:
        # Set the alarm
        signal.alarm(int(seconds))
        yield
    finally:
        # Cancel the alarm
        signal.alarm(0)
        # Restore the original handler
        signal.signal(signal.SIGALRM, original_handler)


async def with_timeout(
    coro: Any,
    timeout_seconds: float,
    operation: str = "operation",
) -> Any:
    """
    Execute a coroutine with a timeout.

    Args:
        coro: Coroutine to execute
        timeout_seconds: Timeout in seconds
        operation: Operation name for error messages

    Returns:
        Coroutine result

    Raises:
        TimeoutError: If operation times out
    """
    try:
        return await asyncio.wait_for(coro, timeout=timeout_seconds)
    except asyncio.TimeoutError:
        logger.warning(
            "Operation timed out",
            operation=operation,
            timeout_seconds=timeout_seconds,
        )
        raise TimeoutError(operation, timeout_seconds)


def timeout(
    seconds: float,
    operation: str | None = None,
) -> Callable:
    """
    Decorator for adding timeout to a function.

    Args:
        seconds: Timeout in seconds
        operation: Operation name for error messages

    Returns:
        Decorated function
    """

    def decorator(func: Callable) -> Callable:
        op_name = operation or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await with_timeout(
                func(*args, **kwargs),
                seconds,
                op_name,
            )

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with timeout_context(seconds, op_name):
                return func(*args, **kwargs)

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


class TimeoutManager:
    """
    Manager for handling operation timeouts with configurable policies.
    """

    def __init__(self, default_timeout: float = 30.0):
        self.default_timeout = default_timeout
        self._operation_timeouts: dict[str, float] = {}

    def set_timeout(self, operation: str, timeout_seconds: float) -> None:
        """Set timeout for a specific operation."""
        self._operation_timeouts[operation] = timeout_seconds

    def get_timeout(self, operation: str) -> float:
        """Get timeout for an operation."""
        return self._operation_timeouts.get(operation, self.default_timeout)

    async def execute(
        self,
        operation: str,
        coro: Any,
        timeout_seconds: float | None = None,
    ) -> Any:
        """
        Execute a coroutine with managed timeout.

        Args:
            operation: Operation name
            coro: Coroutine to execute
            timeout_seconds: Override timeout (optional)

        Returns:
            Coroutine result
        """
        timeout_value = timeout_seconds or self.get_timeout(operation)
        return await with_timeout(coro, timeout_value, operation)

    def execute_sync(
        self,
        operation: str,
        func: Callable[[], T],
        timeout_seconds: float | None = None,
    ) -> T:
        """
        Execute a function with managed timeout.

        Args:
            operation: Operation name
            func: Function to execute
            timeout_seconds: Override timeout (optional)

        Returns:
            Function result
        """
        timeout_value = timeout_seconds or self.get_timeout(operation)
        with timeout_context(timeout_value, operation):
            return func()


class AdaptiveTimeout:
    """
    Adaptive timeout that adjusts based on historical execution times.
    """

    def __init__(
        self,
        initial_timeout: float = 30.0,
        min_timeout: float = 5.0,
        max_timeout: float = 120.0,
        adjustment_factor: float = 1.5,
        history_size: int = 10,
    ):
        self.min_timeout = min_timeout
        self.max_timeout = max_timeout
        self.adjustment_factor = adjustment_factor
        self.history_size = history_size

        self._execution_times: list[float] = []
        self._current_timeout = initial_timeout

    def record_execution(self, duration: float) -> None:
        """Record an execution duration."""
        self._execution_times.append(duration)
        if len(self._execution_times) > self.history_size:
            self._execution_times.pop(0)
        self._adjust_timeout()

    def _adjust_timeout(self) -> None:
        """Adjust timeout based on historical data."""
        if not self._execution_times:
            return

        # Use 95th percentile of historical times
        sorted_times = sorted(self._execution_times)
        p95_index = int(len(sorted_times) * 0.95)
        p95_time = sorted_times[p95_index]

        # Set timeout to adjustment_factor * p95
        new_timeout = p95_time * self.adjustment_factor

        # Clamp to min/max
        self._current_timeout = max(
            self.min_timeout,
            min(self.max_timeout, new_timeout),
        )

    @property
    def timeout(self) -> float:
        """Get current adaptive timeout value."""
        return self._current_timeout

    async def execute(
        self,
        coro: Any,
        operation: str = "operation",
    ) -> Any:
        """
        Execute a coroutine with adaptive timeout.

        Args:
            coro: Coroutine to execute
            operation: Operation name

        Returns:
            Coroutine result
        """
        import time

        start = time.perf_counter()
        try:
            result = await with_timeout(coro, self._current_timeout, operation)
            duration = time.perf_counter() - start
            self.record_execution(duration)
            return result
        except TimeoutError:
            # Don't record timeout as normal execution
            raise


# Global timeout manager
timeout_manager = TimeoutManager()
