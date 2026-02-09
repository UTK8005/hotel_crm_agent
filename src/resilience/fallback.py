"""
Fallback pattern implementation for graceful degradation.
"""

import asyncio
from dataclasses import dataclass
from functools import wraps
from typing import Any, Callable, Generic, TypeVar

import structlog

logger = structlog.get_logger(__name__)

T = TypeVar("T")


@dataclass
class FallbackResult(Generic[T]):
    """Result of a fallback operation."""

    value: T
    source: str  # "primary", "fallback_1", "fallback_2", etc., or "default"
    was_fallback: bool
    error: Exception | None = None


class FallbackChain(Generic[T]):
    """
    A chain of fallback operations.

    Tries primary operation first, then falls back to alternatives in order.
    """

    def __init__(
        self,
        primary: Callable[[], T],
        fallbacks: list[Callable[[], T]] | None = None,
        default: T | None = None,
        default_factory: Callable[[], T] | None = None,
    ):
        """
        Initialize fallback chain.

        Args:
            primary: Primary operation
            fallbacks: List of fallback operations
            default: Default value if all operations fail
            default_factory: Factory for default value (used if default is None)
        """
        self.primary = primary
        self.fallbacks = fallbacks or []
        self.default = default
        self.default_factory = default_factory

    def execute(self) -> FallbackResult[T]:
        """
        Execute the fallback chain synchronously.

        Returns:
            FallbackResult with value and source information
        """
        # Try primary
        try:
            result = self.primary()
            return FallbackResult(
                value=result,
                source="primary",
                was_fallback=False,
            )
        except Exception as primary_error:
            logger.warning(
                "Primary operation failed, trying fallbacks",
                error=str(primary_error),
            )

            # Try fallbacks
            for i, fallback in enumerate(self.fallbacks):
                try:
                    result = fallback()
                    logger.info(
                        "Fallback succeeded",
                        fallback_index=i,
                    )
                    return FallbackResult(
                        value=result,
                        source=f"fallback_{i + 1}",
                        was_fallback=True,
                        error=primary_error,
                    )
                except Exception as fallback_error:
                    logger.warning(
                        "Fallback failed",
                        fallback_index=i,
                        error=str(fallback_error),
                    )
                    continue

            # Use default if available
            if self.default is not None:
                logger.warning("All operations failed, using default value")
                return FallbackResult(
                    value=self.default,
                    source="default",
                    was_fallback=True,
                    error=primary_error,
                )

            if self.default_factory is not None:
                logger.warning("All operations failed, using default factory")
                return FallbackResult(
                    value=self.default_factory(),
                    source="default",
                    was_fallback=True,
                    error=primary_error,
                )

            # No default, re-raise the primary error
            raise primary_error

    async def execute_async(self) -> FallbackResult[T]:
        """
        Execute the fallback chain asynchronously.

        Returns:
            FallbackResult with value and source information
        """
        # Try primary
        try:
            if asyncio.iscoroutinefunction(self.primary):
                result = await self.primary()
            else:
                result = self.primary()
            return FallbackResult(
                value=result,
                source="primary",
                was_fallback=False,
            )
        except Exception as primary_error:
            logger.warning(
                "Primary operation failed, trying fallbacks",
                error=str(primary_error),
            )

            # Try fallbacks
            for i, fallback in enumerate(self.fallbacks):
                try:
                    if asyncio.iscoroutinefunction(fallback):
                        result = await fallback()
                    else:
                        result = fallback()
                    logger.info(
                        "Fallback succeeded",
                        fallback_index=i,
                    )
                    return FallbackResult(
                        value=result,
                        source=f"fallback_{i + 1}",
                        was_fallback=True,
                        error=primary_error,
                    )
                except Exception as fallback_error:
                    logger.warning(
                        "Fallback failed",
                        fallback_index=i,
                        error=str(fallback_error),
                    )
                    continue

            # Use default if available
            if self.default is not None:
                logger.warning("All operations failed, using default value")
                return FallbackResult(
                    value=self.default,
                    source="default",
                    was_fallback=True,
                    error=primary_error,
                )

            if self.default_factory is not None:
                logger.warning("All operations failed, using default factory")
                default_value = self.default_factory()
                if asyncio.iscoroutine(default_value):
                    default_value = await default_value
                return FallbackResult(
                    value=default_value,
                    source="default",
                    was_fallback=True,
                    error=primary_error,
                )

            # No default, re-raise the primary error
            raise primary_error


def with_fallback(
    fallback: Callable[..., T] | T,
    exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable:
    """
    Decorator that adds a fallback to a function.

    Args:
        fallback: Fallback function or static value
        exceptions: Exceptions to catch

    Returns:
        Decorated function
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> T:
            try:
                return await func(*args, **kwargs)
            except exceptions as e:
                logger.warning(
                    "Function failed, using fallback",
                    function=func.__name__,
                    error=str(e),
                )
                if callable(fallback):
                    result = fallback(*args, **kwargs)
                    if asyncio.iscoroutine(result):
                        return await result
                    return result
                return fallback

        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                logger.warning(
                    "Function failed, using fallback",
                    function=func.__name__,
                    error=str(e),
                )
                if callable(fallback):
                    return fallback(*args, **kwargs)
                return fallback

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


class GracefulDegradation:
    """
    Manager for graceful degradation of features.

    Allows features to degrade gracefully when dependencies fail.
    """

    def __init__(self):
        self._degraded_features: set[str] = set()
        self._feature_handlers: dict[str, Callable[[], Any]] = {}

    def register_degraded_handler(
        self,
        feature: str,
        handler: Callable[[], Any],
    ) -> None:
        """Register a handler for degraded mode of a feature."""
        self._feature_handlers[feature] = handler

    def mark_degraded(self, feature: str) -> None:
        """Mark a feature as degraded."""
        self._degraded_features.add(feature)
        logger.warning("Feature marked as degraded", feature=feature)

    def mark_healthy(self, feature: str) -> None:
        """Mark a feature as healthy."""
        self._degraded_features.discard(feature)
        logger.info("Feature marked as healthy", feature=feature)

    def is_degraded(self, feature: str) -> bool:
        """Check if a feature is in degraded mode."""
        return feature in self._degraded_features

    def execute_with_degradation(
        self,
        feature: str,
        normal_func: Callable[[], T],
        degraded_func: Callable[[], T] | None = None,
    ) -> T:
        """
        Execute a function, using degraded mode if feature is degraded.

        Args:
            feature: Feature name
            normal_func: Normal operation
            degraded_func: Degraded operation (optional)

        Returns:
            Function result
        """
        if self.is_degraded(feature):
            if degraded_func:
                return degraded_func()
            elif feature in self._feature_handlers:
                return self._feature_handlers[feature]()
            else:
                raise RuntimeError(f"Feature {feature} is degraded with no handler")
        return normal_func()

    def get_status(self) -> dict[str, bool]:
        """Get degradation status of all features."""
        all_features = set(self._feature_handlers.keys()) | self._degraded_features
        return {
            feature: feature not in self._degraded_features
            for feature in all_features
        }


# Global degradation manager
degradation_manager = GracefulDegradation()
