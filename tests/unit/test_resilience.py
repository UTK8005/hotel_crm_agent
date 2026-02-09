"""
Unit tests for resilience module.
"""

import pytest
import asyncio

from src.resilience.circuit_breaker import CircuitBreaker, CircuitState
from src.resilience.retry import RetryHandler


class TestCircuitBreaker:
    """Tests for CircuitBreaker."""

    def test_initial_state(self):
        """Test that circuit breaker starts closed."""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        assert cb.state == CircuitState.CLOSED

    def test_opens_after_failures(self):
        """Test that circuit opens after threshold failures."""
        cb = CircuitBreaker(name="test", failure_threshold=3)

        for _ in range(3):
            cb.record_failure()

        assert cb.state == CircuitState.OPEN

    def test_stays_closed_under_threshold(self):
        """Test that circuit stays closed under threshold."""
        cb = CircuitBreaker(name="test", failure_threshold=3)

        cb.record_failure()
        cb.record_failure()

        assert cb.state == CircuitState.CLOSED

    def test_success_resets_failures(self):
        """Test that success resets failure count."""
        cb = CircuitBreaker(name="test", failure_threshold=3)

        cb.record_failure()
        cb.record_failure()
        cb.record_success()

        assert cb.failure_count == 0
        assert cb.state == CircuitState.CLOSED


class TestRetryHandler:
    """Tests for RetryHandler."""

    @pytest.mark.asyncio
    async def test_successful_call(self):
        """Test that successful calls return immediately."""
        handler = RetryHandler(max_attempts=3)
        call_count = 0

        async def success_func():
            nonlocal call_count
            call_count += 1
            return "success"

        result = await handler.execute(success_func)
        assert result == "success"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        """Test that handler retries on transient failures."""
        handler = RetryHandler(max_attempts=3, base_delay=0.01)
        call_count = 0

        async def failing_then_success():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Transient error")
            return "success"

        result = await handler.execute(failing_then_success)
        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self):
        """Test that max retries raises exception."""
        handler = RetryHandler(max_attempts=3, base_delay=0.01)

        async def always_fails():
            raise ValueError("Permanent error")

        with pytest.raises(ValueError):
            await handler.execute(always_fails)
