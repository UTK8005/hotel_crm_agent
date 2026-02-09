"""
Content filtering guardrails for PII detection and content safety.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

import structlog

from src.core.config import settings
from src.core.constants import PII_TYPES
from src.core.exceptions import ContentFilterError, PIIDetectedError

logger = structlog.get_logger(__name__)


class PIIType(str, Enum):
    """Types of PII that can be detected."""

    EMAIL = "email"
    PHONE = "phone"
    CREDIT_CARD = "credit_card"
    SSN = "ssn"
    PASSPORT = "passport"
    DRIVER_LICENSE = "driver_license"
    IP_ADDRESS = "ip_address"
    DATE_OF_BIRTH = "date_of_birth"
    ADDRESS = "address"
    NAME = "name"


@dataclass
class PIIMatch:
    """Represents a detected PII match."""

    pii_type: PIIType
    value: str
    start: int
    end: int
    confidence: float


@dataclass
class ContentFilterResult:
    """Result of content filtering."""

    is_safe: bool
    filtered_content: str | None = None
    pii_detected: list[PIIMatch] | None = None
    blocked_reasons: list[str] | None = None


class PIIDetector:
    """
    Detects Personally Identifiable Information (PII) in text.
    Uses pattern matching for common PII types.
    """

    # PII detection patterns
    PATTERNS = {
        PIIType.EMAIL: r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        PIIType.PHONE: r"(\+?1?[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}",
        PIIType.CREDIT_CARD: r"\b(?:\d{4}[-\s]?){3}\d{4}\b",
        PIIType.SSN: r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b",
        PIIType.IP_ADDRESS: r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
        PIIType.DATE_OF_BIRTH: r"\b(?:0?[1-9]|1[0-2])[-/](?:0?[1-9]|[12]\d|3[01])[-/](?:19|20)\d{2}\b",
    }

    def __init__(self, enabled_types: list[PIIType] | None = None):
        self.enabled_types = enabled_types or list(PIIType)
        self.compiled_patterns = {
            pii_type: re.compile(pattern, re.IGNORECASE)
            for pii_type, pattern in self.PATTERNS.items()
            if pii_type in self.enabled_types
        }

    def detect(self, text: str) -> list[PIIMatch]:
        """
        Detect PII in text.

        Args:
            text: Text to analyze

        Returns:
            List of PIIMatch objects
        """
        matches = []

        for pii_type, pattern in self.compiled_patterns.items():
            for match in pattern.finditer(text):
                # Calculate confidence based on pattern specificity
                confidence = self._calculate_confidence(pii_type, match.group())

                matches.append(
                    PIIMatch(
                        pii_type=pii_type,
                        value=match.group(),
                        start=match.start(),
                        end=match.end(),
                        confidence=confidence,
                    )
                )

        return matches

    def _calculate_confidence(self, pii_type: PIIType, value: str) -> float:
        """Calculate confidence score for a PII match."""
        # Base confidence
        confidence = 0.8

        # Adjust based on pattern specificity
        if pii_type == PIIType.EMAIL:
            # Higher confidence for emails with common domains
            common_domains = ["gmail", "yahoo", "outlook", "hotmail"]
            if any(domain in value.lower() for domain in common_domains):
                confidence = 0.95

        elif pii_type == PIIType.CREDIT_CARD:
            # Validate using Luhn algorithm
            if self._luhn_check(re.sub(r"[-\s]", "", value)):
                confidence = 0.95
            else:
                confidence = 0.5

        elif pii_type == PIIType.SSN:
            # Check for valid SSN format
            ssn = re.sub(r"[-\s]", "", value)
            if ssn[0:3] not in ["000", "666"] and ssn[0:3] < "900":
                confidence = 0.9

        elif pii_type == PIIType.IP_ADDRESS:
            # Validate IP address octets
            octets = value.split(".")
            if all(0 <= int(o) <= 255 for o in octets):
                confidence = 0.9
            else:
                confidence = 0.3

        return confidence

    def _luhn_check(self, card_number: str) -> bool:
        """Validate credit card number using Luhn algorithm."""
        try:
            digits = [int(d) for d in card_number if d.isdigit()]
            odd_digits = digits[-1::-2]
            even_digits = digits[-2::-2]
            checksum = sum(odd_digits)
            for d in even_digits:
                checksum += sum(divmod(d * 2, 10))
            return checksum % 10 == 0
        except (ValueError, IndexError):
            return False

    def mask(self, text: str, mask_char: str = "*") -> str:
        """
        Mask PII in text.

        Args:
            text: Text containing PII
            mask_char: Character to use for masking

        Returns:
            Text with PII masked
        """
        matches = self.detect(text)

        # Sort by position (reverse) to maintain correct indices while replacing
        matches.sort(key=lambda m: m.start, reverse=True)

        masked_text = text
        for match in matches:
            # Keep first and last characters visible for context
            value = match.value
            if len(value) > 4:
                masked_value = value[0:2] + mask_char * (len(value) - 4) + value[-2:]
            else:
                masked_value = mask_char * len(value)

            masked_text = masked_text[: match.start] + masked_value + masked_text[match.end :]

        return masked_text


class ContentFilter:
    """
    Filters content for safety, PII, and appropriateness.
    """

    # Words/phrases that indicate unsafe content
    BLOCKED_PATTERNS = [
        r"\b(hack|exploit|attack|breach)\s+(system|server|database|account)\b",
        r"\b(steal|theft|rob)\s+(money|funds|credentials|data)\b",
        r"\bmalware\b",
        r"\bransomware\b",
        r"\bphishing\b",
    ]

    # Sensitive topics that should be flagged
    SENSITIVE_TOPICS = [
        r"\b(suicide|self-harm)\b",
        r"\b(violence|abuse)\b",
        r"\b(discrimination|harassment)\b",
    ]

    def __init__(
        self,
        pii_detector: PIIDetector | None = None,
        block_pii: bool = True,
        mask_pii: bool = True,
    ):
        self.pii_detector = pii_detector or PIIDetector()
        self.block_pii = block_pii
        self.mask_pii = mask_pii

        self.blocked_regex = [
            re.compile(p, re.IGNORECASE) for p in self.BLOCKED_PATTERNS
        ]
        self.sensitive_regex = [
            re.compile(p, re.IGNORECASE) for p in self.SENSITIVE_TOPICS
        ]

    def filter(
        self,
        content: str,
        check_pii: bool = True,
        check_blocked: bool = True,
        check_sensitive: bool = True,
        min_pii_confidence: float = 0.7,
    ) -> ContentFilterResult:
        """
        Filter content for safety and PII.

        Args:
            content: Content to filter
            check_pii: Whether to check for PII
            check_blocked: Whether to check for blocked patterns
            check_sensitive: Whether to check for sensitive topics
            min_pii_confidence: Minimum confidence threshold for PII detection

        Returns:
            ContentFilterResult
        """
        blocked_reasons = []
        pii_matches = []
        filtered_content = content

        # Check for blocked patterns
        if check_blocked:
            for pattern in self.blocked_regex:
                if pattern.search(content):
                    blocked_reasons.append(f"Blocked pattern detected: {pattern.pattern}")

        # Check for sensitive topics (warning only, don't block)
        if check_sensitive:
            for pattern in self.sensitive_regex:
                if pattern.search(content):
                    logger.warning(
                        "Sensitive topic detected",
                        pattern=pattern.pattern,
                        content_preview=content[:100],
                    )

        # Check for PII
        if check_pii and settings.pii_detection_enabled:
            pii_matches = [
                m
                for m in self.pii_detector.detect(content)
                if m.confidence >= min_pii_confidence
            ]

            if pii_matches:
                if self.block_pii:
                    pii_types = list(set(m.pii_type.value for m in pii_matches))
                    blocked_reasons.append(f"PII detected: {', '.join(pii_types)}")

                if self.mask_pii and not blocked_reasons:
                    filtered_content = self.pii_detector.mask(content)

        is_safe = len(blocked_reasons) == 0

        return ContentFilterResult(
            is_safe=is_safe,
            filtered_content=filtered_content if is_safe else None,
            pii_detected=pii_matches if pii_matches else None,
            blocked_reasons=blocked_reasons if blocked_reasons else None,
        )

    def filter_or_raise(
        self,
        content: str,
        **kwargs,
    ) -> str:
        """
        Filter content and raise exception if unsafe.

        Args:
            content: Content to filter
            **kwargs: Additional arguments for filter()

        Returns:
            Filtered content

        Raises:
            PIIDetectedError: If PII is detected and blocking is enabled
            ContentFilterError: If content is blocked
        """
        result = self.filter(content, **kwargs)

        if not result.is_safe:
            if result.pii_detected:
                pii_types = [m.pii_type.value for m in result.pii_detected]
                raise PIIDetectedError(pii_types)
            else:
                raise ContentFilterError("; ".join(result.blocked_reasons or []))

        return result.filtered_content or content


# Global instances
pii_detector = PIIDetector()
content_filter = ContentFilter(pii_detector)
