"""
Retry pattern implementation with exponential backoff and jitter.
"""

import asyncio
import random
from functools import wraps
from typing import Any, Callable, TypeVar

import structlog
from tenacity import (
    AsyncRetrying,
    RetryError,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    stop_after_delay,
    wait_exponential_jitter,
)

from src.core.constants import (
    MAX_RETRIES,
    RETRY_EXPONENTIAL_BASE,
    RETRY_INITIAL_DELAY,
    RETRY_MAX_DELAY,
)
from src.core.exceptions import RetryExhaustedError

logger = structlog.get_logger(__name__)

T = TypeVar("T")


class RetryConfig:
    """Configuration for retry behavior."""

    def __init__(
        self,
        max_attempts: int = MAX_RETRIES,
        initial_delay: float = RETRY_INITIAL_DELAY,
        max_delay: float = RETRY_MAX_DELAY,
        exponential_base: float = RETRY_EXPONENTIAL_BASE,
        jitter: float = 1.0,
        max_time: float | None = None,
        retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
        non_retryable_exceptions: tuple[type[Exception], ...] = (),
    ):
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
        self.max_time = max_time
        self.retryable_exceptions = retryable_exceptions
        self.non_retryable_exceptions = non_retryable_exceptions


class RetryHandler:
    """
    Handler for retry logic with configurable behavior.
    """

    def __init__(self, config: RetryConfig | None = None):
        self.config = config or RetryConfig()

    def _should_retry(self, exception: Exception) -> bool:
        """Determine if an exception should trigger a retry."""
        # Never retry non-retryable exceptions
        if isinstance(exception, self.config.non_retryable_exceptions):
            return False
        # Retry if it's a retryable exception
        return isinstance(exception, self.config.retryable_exceptions)

    def _get_delay(self, attempt: int) -> float:
        """Calculate delay for a given attempt."""
        delay = self.config.initial_delay * (
            self.config.exponential_base ** (attempt - 1)
        )
        delay = min(delay, self.config.max_delay)
        # Add jitter
        jitter_range = delay * self.config.jitter
        delay += random.uniform(-jitter_range / 2, jitter_range / 2)
        return max(0, delay)

    def execute(
        self,
        func: Callable[[], T],
        operation_name: str = "operation",
    ) -> T:
        """
        Execute a function with retry logic.

        Args:
            func: Function to execute
            operation_name: Name for logging

        Returns:
            Function result

        Raises:
            RetryExhaustedError: If all retries are exhausted
        """
        last_exception = None

        for attempt in range(1, self.config.max_attempts + 1):
            try:
                result = func()
                if attempt > 1:
                    logger.info(
                        "Operation succeeded after retry",
                        operation=operation_name,
                        attempt=attempt,
                    )
                return result
            except Exception as e:
                last_exception = e

                if not self._should_retry(e):
                    logger.warning(
                        "Non-retryable exception",
                        operation=operation_name,
                        error=str(e),
                    )
                    raise

                if attempt == self.config.max_attempts:
                    logger.error(
                        "All retry attempts exhausted",
                        operation=operation_name,
                        attempts=attempt,
                        error=str(e),
                    )
                    raise RetryExhaustedError(operation_name, attempt)

                delay = self._get_delay(attempt)
                logger.warning(
                    "Operation failed, retrying",
                    operation=operation_name,
                    attempt=attempt,
                    max_attempts=self.config.max_attempts,
                    delay=delay,
                    error=str(e),
                )
                import time

                time.sleep(delay)

        raise RetryExhaustedError(operation_name, self.config.max_attempts)

    async def execute_async(
        self,
        func: Callable[[], Any],
        operation_name: str = "operation",
    ) -> Any:
        """
        Execute an async function with retry logic.

        Args:
            func: Async function to execute
            operation_name: Name for logging

        Returns:
            Function result

        Raises:
            RetryExhaustedError: If all retries are exhausted
        """
        last_exception = None

        for attempt in range(1, self.config.max_attempts + 1):
            try:
                result = await func()
                if attempt > 1:
                    logger.info(
                        "Operation succeeded after retry",
                        operation=operation_name,
                        attempt=attempt,
                    )
                return result
            except Exception as e:
                last_exception = e

                if not self._should_retry(e):
                    logger.warning(
                        "Non-retryable exception",
                        operation=operation_name,
                        error=str(e),
                    )
                    raise

                if attempt == self.config.max_attempts:
                    logger.error(
                        "All retry attempts exhausted",
                        operation=operation_name,
                        attempts=attempt,
                        error=str(e),
                    )
                    raise RetryExhaustedError(operation_name, attempt)

                delay = self._get_delay(attempt)
                logger.warning(
                    "Operation failed, retrying",
                    operation=operation_name,
                    attempt=attempt,
                    max_attempts=self.config.max_attempts,
                    delay=delay,
                    error=str(e),
                )
                await asyncio.sleep(delay)

        raise RetryExhaustedError(operation_name, self.config.max_attempts)


def retry(
    max_attempts: int = MAX_RETRIES,
    initial_delay: float = RETRY_INITIAL_DELAY,
    max_delay: float = RETRY_MAX_DELAY,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    non_retryable_exceptions: tuple[type[Exception], ...] = (),
) -> Callable:
    """
    Decorator for adding retry logic to a function.

    Args:
        max_attempts: Maximum number of attempts
        initial_delay: Initial delay between retries
        max_delay: Maximum delay between retries
        retryable_exceptions: Exceptions that should trigger retry
        non_retryable_exceptions: Exceptions that should not trigger retry

    Returns:
        Decorated function
    """
    config = RetryConfig(
        max_attempts=max_attempts,
        initial_delay=initial_delay,
        max_delay=max_delay,
        retryable_exceptions=retryable_exceptions,
        non_retryable_exceptions=non_retryable_exceptions,
    )
    handler = RetryHandler(config)

    def decorator(func: Callable) -> Callable:
        operation_name = f"{func.__module__}.{func.__name__}"

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await handler.execute_async(
                lambda: func(*args, **kwargs),
                operation_name,
            )

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return handler.execute(
                lambda: func(*args, **kwargs),
                operation_name,
            )

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def retry_with_tenacity(
    max_attempts: int = MAX_RETRIES,
    initial_delay: float = RETRY_INITIAL_DELAY,
    max_delay: float = RETRY_MAX_DELAY,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable:
    """
    Decorator using tenacity library for advanced retry functionality.

    Args:
        max_attempts: Maximum number of attempts
        initial_delay: Initial delay between retries
        max_delay: Maximum delay between retries
        retryable_exceptions: Exceptions that should trigger retry

    Returns:
        Decorated function
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential_jitter(
                    initial=initial_delay,
                    max=max_delay,
                ),
                retry=retry_if_exception_type(retryable_exceptions),
                reraise=True,
            ):
                with attempt:
                    return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            for attempt in Retrying(
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential_jitter(
                    initial=initial_delay,
                    max=max_delay,
                ),
                retry=retry_if_exception_type(retryable_exceptions),
                reraise=True,
            ):
                with attempt:
                    return func(*args, **kwargs)

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator
