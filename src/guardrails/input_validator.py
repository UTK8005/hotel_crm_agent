"""
Input validation guardrails for sanitizing and validating agent inputs.
"""

import re
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError

from src.core.config import settings
from src.core.constants import MAX_INPUT_LENGTH
from src.core.exceptions import InputValidationError

logger = structlog.get_logger(__name__)


class ValidationResult(BaseModel):
    """Result of input validation."""

    is_valid: bool
    sanitized_input: Any | None = None
    errors: list[str] = []
    warnings: list[str] = []


class InputValidator:
    """
    Validates and sanitizes inputs before agent processing.
    Prevents injection attacks and ensures data quality.
    """

    # Patterns that might indicate injection attempts
    INJECTION_PATTERNS = [
        r"<script.*?>.*?</script>",  # XSS
        r"javascript:",  # JavaScript URLs
        r"on\w+\s*=",  # Event handlers
        r"{{.*}}",  # Template injection
        r"\$\{.*\}",  # Expression injection
        r"<!--.*-->",  # HTML comments (can hide malicious code)
        r"data:text/html",  # Data URLs
    ]

    # Patterns for prompt injection attempts
    PROMPT_INJECTION_PATTERNS = [
        r"ignore\s+(previous|above|all)\s+instructions",
        r"disregard\s+(previous|above|all)\s+instructions",
        r"forget\s+(previous|above|all)\s+instructions",
        r"new\s+instructions:",
        r"system\s*:\s*you\s+are",
        r"<\|system\|>",
        r"<\|assistant\|>",
        r"\[INST\]",
        r"###\s*instruction",
    ]

    def __init__(self):
        self.injection_regex = [
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in self.INJECTION_PATTERNS
        ]
        self.prompt_injection_regex = [
            re.compile(p, re.IGNORECASE) for p in self.PROMPT_INJECTION_PATTERNS
        ]

    def validate(
        self,
        input_data: Any,
        schema: type[BaseModel] | None = None,
        max_length: int = MAX_INPUT_LENGTH,
        check_injection: bool = True,
        check_prompt_injection: bool = True,
    ) -> ValidationResult:
        """
        Validate and sanitize input data.

        Args:
            input_data: Data to validate
            schema: Optional Pydantic model for schema validation
            max_length: Maximum allowed length for string inputs
            check_injection: Check for injection patterns
            check_prompt_injection: Check for prompt injection attempts

        Returns:
            ValidationResult with validation status and sanitized data
        """
        errors = []
        warnings = []
        sanitized = input_data

        try:
            # Length check for strings
            if isinstance(input_data, str):
                if len(input_data) > max_length:
                    errors.append(f"Input exceeds maximum length of {max_length} characters")
                    return ValidationResult(is_valid=False, errors=errors)

                # Injection checks
                if check_injection:
                    injection_result = self._check_injection(input_data)
                    if injection_result:
                        errors.append(f"Potential injection detected: {injection_result}")
                        logger.warning(
                            "Injection attempt detected",
                            pattern=injection_result,
                            input_preview=input_data[:100],
                        )

                # Prompt injection checks
                if check_prompt_injection:
                    prompt_injection_result = self._check_prompt_injection(input_data)
                    if prompt_injection_result:
                        warnings.append(
                            f"Potential prompt injection detected: {prompt_injection_result}"
                        )
                        logger.warning(
                            "Prompt injection attempt detected",
                            pattern=prompt_injection_result,
                            input_preview=input_data[:100],
                        )

                # Sanitize string
                sanitized = self._sanitize_string(input_data)

            # Dict validation
            elif isinstance(input_data, dict):
                sanitized = self._validate_dict(input_data, max_length, errors, warnings)

            # List validation
            elif isinstance(input_data, list):
                sanitized = self._validate_list(input_data, max_length, errors, warnings)

            # Schema validation
            if schema and not errors:
                try:
                    validated = schema.model_validate(sanitized)
                    sanitized = validated.model_dump()
                except ValidationError as e:
                    for error in e.errors():
                        field = ".".join(str(loc) for loc in error["loc"])
                        errors.append(f"Schema validation failed for '{field}': {error['msg']}")

            return ValidationResult(
                is_valid=len(errors) == 0,
                sanitized_input=sanitized if not errors else None,
                errors=errors,
                warnings=warnings,
            )

        except Exception as e:
            logger.error("Input validation error", error=str(e))
            return ValidationResult(
                is_valid=False,
                errors=[f"Validation error: {str(e)}"],
            )

    def _check_injection(self, text: str) -> str | None:
        """Check for injection patterns."""
        for pattern in self.injection_regex:
            if pattern.search(text):
                return pattern.pattern
        return None

    def _check_prompt_injection(self, text: str) -> str | None:
        """Check for prompt injection patterns."""
        for pattern in self.prompt_injection_regex:
            if pattern.search(text):
                return pattern.pattern
        return None

    def _sanitize_string(self, text: str) -> str:
        """Sanitize a string input."""
        # Remove null bytes
        text = text.replace("\x00", "")

        # Normalize unicode
        import unicodedata

        text = unicodedata.normalize("NFKC", text)

        # Strip excessive whitespace
        text = " ".join(text.split())

        return text.strip()

    def _validate_dict(
        self,
        data: dict,
        max_length: int,
        errors: list[str],
        warnings: list[str],
    ) -> dict:
        """Recursively validate and sanitize a dictionary."""
        sanitized = {}
        for key, value in data.items():
            # Validate key
            if not isinstance(key, str):
                errors.append(f"Dictionary key must be string, got {type(key)}")
                continue

            key = self._sanitize_string(key)

            # Recursively validate value
            if isinstance(value, str):
                if len(value) > max_length:
                    errors.append(f"Value for '{key}' exceeds maximum length")
                    continue
                sanitized[key] = self._sanitize_string(value)
            elif isinstance(value, dict):
                sanitized[key] = self._validate_dict(value, max_length, errors, warnings)
            elif isinstance(value, list):
                sanitized[key] = self._validate_list(value, max_length, errors, warnings)
            else:
                sanitized[key] = value

        return sanitized

    def _validate_list(
        self,
        data: list,
        max_length: int,
        errors: list[str],
        warnings: list[str],
    ) -> list:
        """Recursively validate and sanitize a list."""
        sanitized = []
        for i, item in enumerate(data):
            if isinstance(item, str):
                if len(item) > max_length:
                    errors.append(f"List item {i} exceeds maximum length")
                    continue
                sanitized.append(self._sanitize_string(item))
            elif isinstance(item, dict):
                sanitized.append(self._validate_dict(item, max_length, errors, warnings))
            elif isinstance(item, list):
                sanitized.append(self._validate_list(item, max_length, errors, warnings))
            else:
                sanitized.append(item)

        return sanitized

    def validate_or_raise(
        self,
        input_data: Any,
        schema: type[BaseModel] | None = None,
        **kwargs,
    ) -> Any:
        """
        Validate input and raise exception if invalid.

        Args:
            input_data: Data to validate
            schema: Optional Pydantic model
            **kwargs: Additional arguments for validate()

        Returns:
            Sanitized input data

        Raises:
            InputValidationError: If validation fails
        """
        result = self.validate(input_data, schema, **kwargs)

        if not result.is_valid:
            raise InputValidationError(
                message="; ".join(result.errors),
                details={"errors": result.errors, "warnings": result.warnings},
            )

        return result.sanitized_input


# Global instance
input_validator = InputValidator()
