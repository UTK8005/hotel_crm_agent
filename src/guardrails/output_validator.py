"""
Output validation guardrails for validating and sanitizing agent outputs.
"""

import json
import re
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError

from src.core.constants import MAX_OUTPUT_LENGTH
from src.core.exceptions import OutputValidationError

logger = structlog.get_logger(__name__)


class OutputValidationResult(BaseModel):
    """Result of output validation."""

    is_valid: bool
    validated_output: Any | None = None
    errors: list[str] = []
    warnings: list[str] = []
    confidence_score: float = 1.0


class OutputValidator:
    """
    Validates agent outputs before returning to user or executing actions.
    Ensures outputs are safe, properly formatted, and meet quality standards.
    """

    # Patterns that should not appear in outputs
    DANGEROUS_PATTERNS = [
        r"<script.*?>.*?</script>",  # XSS
        r"javascript:",
        r"data:text/html",
        r"file://",  # Local file access
        r"\\\\",  # UNC paths
    ]

    # Patterns indicating potential hallucination
    HALLUCINATION_INDICATORS = [
        r"as an ai",
        r"i cannot",
        r"i don't have access",
        r"i'm not able to",
        r"my training data",
        r"as of my knowledge cutoff",
    ]

    def __init__(self):
        self.dangerous_regex = [
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in self.DANGEROUS_PATTERNS
        ]
        self.hallucination_regex = [
            re.compile(p, re.IGNORECASE) for p in self.HALLUCINATION_INDICATORS
        ]

    def validate(
        self,
        output_data: Any,
        schema: type[BaseModel] | None = None,
        max_length: int = MAX_OUTPUT_LENGTH,
        check_dangerous: bool = True,
        check_hallucination: bool = True,
        required_fields: list[str] | None = None,
    ) -> OutputValidationResult:
        """
        Validate and sanitize output data.

        Args:
            output_data: Data to validate
            schema: Optional Pydantic model for schema validation
            max_length: Maximum allowed length
            check_dangerous: Check for dangerous patterns
            check_hallucination: Check for hallucination indicators
            required_fields: List of required fields for dict outputs

        Returns:
            OutputValidationResult with validation status
        """
        errors = []
        warnings = []
        validated = output_data
        confidence = 1.0

        try:
            # Handle string outputs
            if isinstance(output_data, str):
                if len(output_data) > max_length:
                    errors.append(f"Output exceeds maximum length of {max_length}")
                    return OutputValidationResult(is_valid=False, errors=errors)

                if check_dangerous:
                    dangerous = self._check_dangerous_patterns(output_data)
                    if dangerous:
                        errors.append(f"Dangerous pattern detected: {dangerous}")
                        logger.warning("Dangerous pattern in output", pattern=dangerous)

                if check_hallucination:
                    hallucination = self._check_hallucination(output_data)
                    if hallucination:
                        warnings.append(f"Possible hallucination indicator: {hallucination}")
                        confidence *= 0.8

                validated = output_data.strip()

            # Handle JSON string outputs
            elif isinstance(output_data, str) and self._looks_like_json(output_data):
                try:
                    parsed = json.loads(output_data)
                    validated = parsed
                except json.JSONDecodeError as e:
                    errors.append(f"Invalid JSON output: {e}")

            # Handle dict outputs
            elif isinstance(output_data, dict):
                # Check required fields
                if required_fields:
                    missing = [f for f in required_fields if f not in output_data]
                    if missing:
                        errors.append(f"Missing required fields: {', '.join(missing)}")

                # Recursively validate dict values
                validated = self._validate_dict(output_data, errors, warnings)

            # Schema validation
            if schema and not errors:
                try:
                    validated_model = schema.model_validate(validated)
                    validated = validated_model.model_dump()
                except ValidationError as e:
                    for error in e.errors():
                        field = ".".join(str(loc) for loc in error["loc"])
                        errors.append(f"Schema validation failed for '{field}': {error['msg']}")

            # Adjust confidence based on warnings
            if warnings:
                confidence *= 0.9 ** len(warnings)

            return OutputValidationResult(
                is_valid=len(errors) == 0,
                validated_output=validated if not errors else None,
                errors=errors,
                warnings=warnings,
                confidence_score=max(0.0, min(1.0, confidence)),
            )

        except Exception as e:
            logger.error("Output validation error", error=str(e))
            return OutputValidationResult(
                is_valid=False,
                errors=[f"Validation error: {str(e)}"],
            )

    def _check_dangerous_patterns(self, text: str) -> str | None:
        """Check for dangerous patterns in output."""
        for pattern in self.dangerous_regex:
            if pattern.search(text):
                return pattern.pattern
        return None

    def _check_hallucination(self, text: str) -> str | None:
        """Check for hallucination indicators."""
        for pattern in self.hallucination_regex:
            if pattern.search(text):
                return pattern.pattern
        return None

    def _looks_like_json(self, text: str) -> bool:
        """Check if string looks like JSON."""
        text = text.strip()
        return (text.startswith("{") and text.endswith("}")) or (
            text.startswith("[") and text.endswith("]")
        )

    def _validate_dict(
        self,
        data: dict,
        errors: list[str],
        warnings: list[str],
    ) -> dict:
        """Recursively validate dictionary output."""
        validated = {}
        for key, value in data.items():
            if isinstance(value, str):
                dangerous = self._check_dangerous_patterns(value)
                if dangerous:
                    errors.append(f"Dangerous pattern in '{key}': {dangerous}")
                    continue
                validated[key] = value
            elif isinstance(value, dict):
                validated[key] = self._validate_dict(value, errors, warnings)
            elif isinstance(value, list):
                validated[key] = self._validate_list(value, errors, warnings)
            else:
                validated[key] = value
        return validated

    def _validate_list(
        self,
        data: list,
        errors: list[str],
        warnings: list[str],
    ) -> list:
        """Recursively validate list output."""
        validated = []
        for item in data:
            if isinstance(item, str):
                dangerous = self._check_dangerous_patterns(item)
                if dangerous:
                    continue
                validated.append(item)
            elif isinstance(item, dict):
                validated.append(self._validate_dict(item, errors, warnings))
            elif isinstance(item, list):
                validated.append(self._validate_list(item, errors, warnings))
            else:
                validated.append(item)
        return validated

    def validate_json_output(
        self,
        output: str,
        schema: type[BaseModel] | None = None,
    ) -> OutputValidationResult:
        """
        Validate JSON output specifically.

        Args:
            output: JSON string output
            schema: Optional Pydantic model for validation

        Returns:
            OutputValidationResult
        """
        errors = []

        try:
            # Parse JSON
            parsed = json.loads(output)
        except json.JSONDecodeError as e:
            return OutputValidationResult(
                is_valid=False,
                errors=[f"Invalid JSON: {e}"],
            )

        # Validate against schema if provided
        return self.validate(parsed, schema=schema)

    def validate_or_raise(
        self,
        output_data: Any,
        schema: type[BaseModel] | None = None,
        **kwargs,
    ) -> Any:
        """
        Validate output and raise exception if invalid.

        Args:
            output_data: Data to validate
            schema: Optional Pydantic model
            **kwargs: Additional arguments for validate()

        Returns:
            Validated output data

        Raises:
            OutputValidationError: If validation fails
        """
        result = self.validate(output_data, schema, **kwargs)

        if not result.is_valid:
            raise OutputValidationError(
                message="; ".join(result.errors),
                details={
                    "errors": result.errors,
                    "warnings": result.warnings,
                },
            )

        return result.validated_output


# Global instance
output_validator = OutputValidator()
