"""
Unified guardrails manager that combines all guardrail components.
"""

from typing import Any

import structlog
from pydantic import BaseModel

from src.core.config import settings
from src.core.exceptions import GuardrailError
from src.core.types import AgentInput, AgentOutput
from src.guardrails.action_limiter import (
    ActionAllowlist,
    ActionBudget,
    ActionLimiter,
)
from src.guardrails.content_filter import ContentFilter, PIIDetector
from src.guardrails.input_validator import InputValidator, ValidationResult
from src.guardrails.output_validator import OutputValidationResult, OutputValidator

logger = structlog.get_logger(__name__)


class GuardrailsConfig(BaseModel):
    """Configuration for guardrails."""

    # Input validation
    validate_input: bool = True
    max_input_length: int = 10000
    check_injection: bool = True
    check_prompt_injection: bool = True

    # Output validation
    validate_output: bool = True
    max_output_length: int = 50000
    check_dangerous_output: bool = True
    check_hallucination: bool = True

    # Action limiting
    enable_rate_limiting: bool = True
    enable_action_allowlist: bool = True

    # Content filtering
    enable_pii_detection: bool = True
    mask_pii: bool = True
    block_on_pii: bool = False
    min_pii_confidence: float = 0.7


class GuardrailsResult(BaseModel):
    """Result of guardrails check."""

    passed: bool
    input_valid: bool = True
    output_valid: bool = True
    action_allowed: bool = True
    content_safe: bool = True
    errors: list[str] = []
    warnings: list[str] = []
    sanitized_input: Any | None = None
    sanitized_output: Any | None = None
    confidence_adjustment: float = 1.0


class GuardrailsManager:
    """
    Unified manager for all guardrails.
    Provides a single interface for applying guardrails to agent operations.
    """

    def __init__(
        self,
        config: GuardrailsConfig | None = None,
        input_validator: InputValidator | None = None,
        output_validator: OutputValidator | None = None,
        action_limiter: ActionLimiter | None = None,
        action_allowlist: ActionAllowlist | None = None,
        content_filter: ContentFilter | None = None,
    ):
        self.config = config or GuardrailsConfig()
        self.input_validator = input_validator or InputValidator()
        self.output_validator = output_validator or OutputValidator()
        self.action_limiter = action_limiter or ActionLimiter()
        self.action_allowlist = action_allowlist or ActionAllowlist()
        self.content_filter = content_filter or ContentFilter()

    def check_input(
        self,
        input_data: Any,
        schema: type[BaseModel] | None = None,
    ) -> GuardrailsResult:
        """
        Check input data against guardrails.

        Args:
            input_data: Input data to check
            schema: Optional Pydantic schema for validation

        Returns:
            GuardrailsResult
        """
        errors = []
        warnings = []
        sanitized = input_data

        if not self.config.validate_input:
            return GuardrailsResult(
                passed=True,
                sanitized_input=input_data,
            )

        # Validate input
        result = self.input_validator.validate(
            input_data,
            schema=schema,
            max_length=self.config.max_input_length,
            check_injection=self.config.check_injection,
            check_prompt_injection=self.config.check_prompt_injection,
        )

        if not result.is_valid:
            errors.extend(result.errors)
        else:
            sanitized = result.sanitized_input

        warnings.extend(result.warnings)

        # Content filtering on string inputs
        if self.config.enable_pii_detection and isinstance(input_data, str):
            filter_result = self.content_filter.filter(
                input_data,
                check_pii=True,
                min_pii_confidence=self.config.min_pii_confidence,
            )

            if not filter_result.is_safe:
                if self.config.block_on_pii:
                    errors.extend(filter_result.blocked_reasons or [])
                else:
                    warnings.extend(filter_result.blocked_reasons or [])

            if filter_result.filtered_content and self.config.mask_pii:
                sanitized = filter_result.filtered_content

        return GuardrailsResult(
            passed=len(errors) == 0,
            input_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized_input=sanitized if not errors else None,
        )

    def check_output(
        self,
        output_data: Any,
        schema: type[BaseModel] | None = None,
        required_fields: list[str] | None = None,
    ) -> GuardrailsResult:
        """
        Check output data against guardrails.

        Args:
            output_data: Output data to check
            schema: Optional Pydantic schema for validation
            required_fields: List of required fields

        Returns:
            GuardrailsResult
        """
        errors = []
        warnings = []
        sanitized = output_data
        confidence_adjustment = 1.0

        if not self.config.validate_output:
            return GuardrailsResult(
                passed=True,
                sanitized_output=output_data,
            )

        # Validate output
        result = self.output_validator.validate(
            output_data,
            schema=schema,
            max_length=self.config.max_output_length,
            check_dangerous=self.config.check_dangerous_output,
            check_hallucination=self.config.check_hallucination,
            required_fields=required_fields,
        )

        if not result.is_valid:
            errors.extend(result.errors)
        else:
            sanitized = result.validated_output

        warnings.extend(result.warnings)
        confidence_adjustment = result.confidence_score

        # Content filtering
        if self.config.enable_pii_detection and isinstance(output_data, str):
            filter_result = self.content_filter.filter(
                output_data,
                check_pii=True,
                min_pii_confidence=self.config.min_pii_confidence,
            )

            if self.config.mask_pii and filter_result.filtered_content:
                sanitized = filter_result.filtered_content

        return GuardrailsResult(
            passed=len(errors) == 0,
            output_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            sanitized_output=sanitized if not errors else None,
            confidence_adjustment=confidence_adjustment,
        )

    def check_action(
        self,
        agent_type: str,
        action: str,
        agent_id: str,
        cost: float = 0.0,
    ) -> GuardrailsResult:
        """
        Check if an action is allowed for an agent.

        Args:
            agent_type: Type of agent
            action: Action to perform
            agent_id: Agent identifier
            cost: Cost of the action

        Returns:
            GuardrailsResult
        """
        errors = []
        warnings = []

        # Check action allowlist
        if self.config.enable_action_allowlist:
            if not self.action_allowlist.is_allowed(agent_type, action):
                errors.append(
                    f"Action '{action}' not allowed for agent type '{agent_type}'"
                )
                logger.warning(
                    "Action not allowed",
                    agent_type=agent_type,
                    action=action,
                )

        # Check rate limits
        if self.config.enable_rate_limiting and not errors:
            try:
                self.action_limiter.check_and_increment(agent_id, action, cost)
            except Exception as e:
                errors.append(str(e))
                logger.warning(
                    "Rate limit exceeded",
                    agent_id=agent_id,
                    action=action,
                    error=str(e),
                )

        return GuardrailsResult(
            passed=len(errors) == 0,
            action_allowed=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def apply_all(
        self,
        agent_type: str,
        agent_id: str,
        input_data: Any | None = None,
        output_data: Any | None = None,
        action: str | None = None,
        input_schema: type[BaseModel] | None = None,
        output_schema: type[BaseModel] | None = None,
        cost: float = 0.0,
    ) -> GuardrailsResult:
        """
        Apply all applicable guardrails.

        Args:
            agent_type: Type of agent
            agent_id: Agent identifier
            input_data: Optional input data to validate
            output_data: Optional output data to validate
            action: Optional action to check
            input_schema: Optional schema for input validation
            output_schema: Optional schema for output validation
            cost: Cost of the operation

        Returns:
            Combined GuardrailsResult
        """
        all_errors = []
        all_warnings = []
        sanitized_input = input_data
        sanitized_output = output_data
        confidence_adjustment = 1.0

        # Check input
        if input_data is not None:
            input_result = self.check_input(input_data, input_schema)
            all_errors.extend(input_result.errors)
            all_warnings.extend(input_result.warnings)
            if input_result.passed:
                sanitized_input = input_result.sanitized_input

        # Check action
        if action is not None:
            action_result = self.check_action(agent_type, action, agent_id, cost)
            all_errors.extend(action_result.errors)
            all_warnings.extend(action_result.warnings)

        # Check output
        if output_data is not None:
            output_result = self.check_output(output_data, output_schema)
            all_errors.extend(output_result.errors)
            all_warnings.extend(output_result.warnings)
            if output_result.passed:
                sanitized_output = output_result.sanitized_output
            confidence_adjustment = output_result.confidence_adjustment

        return GuardrailsResult(
            passed=len(all_errors) == 0,
            input_valid=input_data is None or sanitized_input is not None,
            output_valid=output_data is None or sanitized_output is not None,
            action_allowed=action is None or not any("not allowed" in e for e in all_errors),
            errors=all_errors,
            warnings=all_warnings,
            sanitized_input=sanitized_input,
            sanitized_output=sanitized_output,
            confidence_adjustment=confidence_adjustment,
        )

    def set_agent_budget(self, agent_id: str, budget: ActionBudget) -> None:
        """Set custom budget for an agent."""
        self.action_limiter.set_budget(agent_id, budget)

    def get_agent_usage(self, agent_id: str) -> dict[str, Any]:
        """Get usage statistics for an agent."""
        return self.action_limiter.get_usage(agent_id)


# Global instance
guardrails_manager = GuardrailsManager()


def get_guardrails_manager() -> GuardrailsManager:
    """Get the global guardrails manager instance."""
    return guardrails_manager
