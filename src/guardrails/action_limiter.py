"""
Action limiting guardrails for rate limiting and action budgets.
"""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import structlog
from redis import Redis

from src.core.config import settings
from src.core.constants import (
    COST_BUDGET_WARNING_THRESHOLD,
    DEFAULT_RATE_LIMIT_BURST,
    DEFAULT_RATE_LIMIT_PER_MINUTE,
)
from src.core.exceptions import ActionLimitError

logger = structlog.get_logger(__name__)


@dataclass
class ActionBudget:
    """Budget configuration for actions."""

    max_actions_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE
    max_actions_per_hour: int = DEFAULT_RATE_LIMIT_PER_MINUTE * 60
    max_actions_per_day: int = DEFAULT_RATE_LIMIT_PER_MINUTE * 60 * 24
    max_cost_per_hour: float = 10.0
    max_cost_per_day: float = 100.0
    burst_limit: int = DEFAULT_RATE_LIMIT_BURST


@dataclass
class ActionUsage:
    """Tracks action usage for an agent or session."""

    actions_minute: int = 0
    actions_hour: int = 0
    actions_day: int = 0
    cost_hour: float = 0.0
    cost_day: float = 0.0
    last_action_time: float = field(default_factory=time.time)
    minute_window_start: float = field(default_factory=time.time)
    hour_window_start: float = field(default_factory=time.time)
    day_window_start: float = field(default_factory=time.time)


class ActionLimiter:
    """
    Manages action rate limiting and budgets.
    Supports both in-memory and Redis-backed limiting.
    """

    def __init__(
        self,
        redis_client: Redis | None = None,
        default_budget: ActionBudget | None = None,
    ):
        self.redis = redis_client
        self.default_budget = default_budget or ActionBudget()

        # In-memory tracking (fallback)
        self._usage: dict[str, ActionUsage] = defaultdict(ActionUsage)
        self._budgets: dict[str, ActionBudget] = {}

    def set_budget(self, key: str, budget: ActionBudget) -> None:
        """Set custom budget for a key (agent/session/user)."""
        self._budgets[key] = budget

    def get_budget(self, key: str) -> ActionBudget:
        """Get budget for a key, or default."""
        return self._budgets.get(key, self.default_budget)

    def check_and_increment(
        self,
        key: str,
        action: str,
        cost: float = 0.0,
    ) -> bool:
        """
        Check if action is allowed and increment counters.

        Args:
            key: Identifier (agent_id, session_id, etc.)
            action: Action being performed
            cost: Cost of the action (for cost budgets)

        Returns:
            True if action is allowed

        Raises:
            ActionLimitError: If limit is exceeded
        """
        if self.redis:
            return self._check_redis(key, action, cost)
        else:
            return self._check_memory(key, action, cost)

    def _check_memory(self, key: str, action: str, cost: float) -> bool:
        """Check limits using in-memory storage."""
        now = time.time()
        usage = self._usage[key]
        budget = self.get_budget(key)

        # Reset windows if expired
        if now - usage.minute_window_start >= 60:
            usage.actions_minute = 0
            usage.minute_window_start = now

        if now - usage.hour_window_start >= 3600:
            usage.actions_hour = 0
            usage.cost_hour = 0.0
            usage.hour_window_start = now

        if now - usage.day_window_start >= 86400:
            usage.actions_day = 0
            usage.cost_day = 0.0
            usage.day_window_start = now

        # Check limits
        if usage.actions_minute >= budget.max_actions_per_minute:
            logger.warning(
                "Rate limit exceeded",
                key=key,
                action=action,
                limit="per_minute",
                current=usage.actions_minute,
            )
            raise ActionLimitError(action, budget.max_actions_per_minute)

        if usage.actions_hour >= budget.max_actions_per_hour:
            logger.warning(
                "Rate limit exceeded",
                key=key,
                action=action,
                limit="per_hour",
            )
            raise ActionLimitError(action, budget.max_actions_per_hour)

        if usage.cost_hour + cost > budget.max_cost_per_hour:
            logger.warning(
                "Cost budget exceeded",
                key=key,
                action=action,
                limit="cost_per_hour",
            )
            raise ActionLimitError(action, int(budget.max_cost_per_hour))

        if usage.cost_day + cost > budget.max_cost_per_day:
            logger.warning(
                "Cost budget exceeded",
                key=key,
                action=action,
                limit="cost_per_day",
            )
            raise ActionLimitError(action, int(budget.max_cost_per_day))

        # Increment counters
        usage.actions_minute += 1
        usage.actions_hour += 1
        usage.actions_day += 1
        usage.cost_hour += cost
        usage.cost_day += cost
        usage.last_action_time = now

        # Log warning if approaching limits
        if usage.cost_hour >= budget.max_cost_per_hour * COST_BUDGET_WARNING_THRESHOLD:
            logger.info(
                "Approaching cost budget",
                key=key,
                current_cost=usage.cost_hour,
                limit=budget.max_cost_per_hour,
            )

        return True

    def _check_redis(self, key: str, action: str, cost: float) -> bool:
        """Check limits using Redis for distributed rate limiting."""
        budget = self.get_budget(key)
        now = int(time.time())

        # Use Redis pipeline for efficiency
        pipe = self.redis.pipeline()

        # Keys for different time windows
        minute_key = f"ratelimit:{key}:minute:{now // 60}"
        hour_key = f"ratelimit:{key}:hour:{now // 3600}"
        day_key = f"ratelimit:{key}:day:{now // 86400}"
        cost_hour_key = f"ratelimit:{key}:cost_hour:{now // 3600}"
        cost_day_key = f"ratelimit:{key}:cost_day:{now // 86400}"

        # Get current counts
        pipe.get(minute_key)
        pipe.get(hour_key)
        pipe.get(day_key)
        pipe.get(cost_hour_key)
        pipe.get(cost_day_key)
        results = pipe.execute()

        minute_count = int(results[0] or 0)
        hour_count = int(results[1] or 0)
        day_count = int(results[2] or 0)
        cost_hour = float(results[3] or 0)
        cost_day = float(results[4] or 0)

        # Check limits
        if minute_count >= budget.max_actions_per_minute:
            raise ActionLimitError(action, budget.max_actions_per_minute)

        if hour_count >= budget.max_actions_per_hour:
            raise ActionLimitError(action, budget.max_actions_per_hour)

        if cost_hour + cost > budget.max_cost_per_hour:
            raise ActionLimitError(action, int(budget.max_cost_per_hour))

        # Increment counters
        pipe = self.redis.pipeline()
        pipe.incr(minute_key)
        pipe.expire(minute_key, 120)  # 2 minute TTL
        pipe.incr(hour_key)
        pipe.expire(hour_key, 7200)  # 2 hour TTL
        pipe.incr(day_key)
        pipe.expire(day_key, 172800)  # 2 day TTL
        pipe.incrbyfloat(cost_hour_key, cost)
        pipe.expire(cost_hour_key, 7200)
        pipe.incrbyfloat(cost_day_key, cost)
        pipe.expire(cost_day_key, 172800)
        pipe.execute()

        return True

    def get_usage(self, key: str) -> dict[str, Any]:
        """Get current usage stats for a key."""
        if self.redis:
            now = int(time.time())
            return {
                "actions_minute": int(
                    self.redis.get(f"ratelimit:{key}:minute:{now // 60}") or 0
                ),
                "actions_hour": int(
                    self.redis.get(f"ratelimit:{key}:hour:{now // 3600}") or 0
                ),
                "actions_day": int(
                    self.redis.get(f"ratelimit:{key}:day:{now // 86400}") or 0
                ),
                "cost_hour": float(
                    self.redis.get(f"ratelimit:{key}:cost_hour:{now // 3600}") or 0
                ),
                "cost_day": float(
                    self.redis.get(f"ratelimit:{key}:cost_day:{now // 86400}") or 0
                ),
            }
        else:
            usage = self._usage.get(key)
            if not usage:
                return {}
            return {
                "actions_minute": usage.actions_minute,
                "actions_hour": usage.actions_hour,
                "actions_day": usage.actions_day,
                "cost_hour": usage.cost_hour,
                "cost_day": usage.cost_day,
            }

    def reset(self, key: str) -> None:
        """Reset usage counters for a key."""
        if self.redis:
            now = int(time.time())
            keys_to_delete = [
                f"ratelimit:{key}:minute:{now // 60}",
                f"ratelimit:{key}:hour:{now // 3600}",
                f"ratelimit:{key}:day:{now // 86400}",
                f"ratelimit:{key}:cost_hour:{now // 3600}",
                f"ratelimit:{key}:cost_day:{now // 86400}",
            ]
            self.redis.delete(*keys_to_delete)
        else:
            if key in self._usage:
                del self._usage[key]


class ActionAllowlist:
    """
    Manages allowed actions per agent type.
    Ensures agents can only perform authorized actions.
    """

    def __init__(self, allowed_actions: dict[str, list[str]] | None = None):
        from src.core.constants import AGENT_ALLOWED_ACTIONS

        self.allowed_actions = allowed_actions or AGENT_ALLOWED_ACTIONS

    def is_allowed(self, agent_type: str, action: str) -> bool:
        """Check if an action is allowed for an agent type."""
        allowed = self.allowed_actions.get(agent_type, [])
        return action in allowed or "*" in allowed

    def get_allowed_actions(self, agent_type: str) -> list[str]:
        """Get list of allowed actions for an agent type."""
        return self.allowed_actions.get(agent_type, [])

    def add_allowed_action(self, agent_type: str, action: str) -> None:
        """Add an allowed action for an agent type."""
        if agent_type not in self.allowed_actions:
            self.allowed_actions[agent_type] = []
        if action not in self.allowed_actions[agent_type]:
            self.allowed_actions[agent_type].append(action)


# Global instances
action_limiter = ActionLimiter()
action_allowlist = ActionAllowlist()
