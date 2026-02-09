"""
LLM client wrapper for OpenRouter integration.
Provides a unified interface for LLM interactions with built-in resilience.
"""

import json
from typing import Any, AsyncGenerator

import structlog
from openai import AsyncOpenAI, OpenAI
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.core.config import settings
from src.core.constants import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
    MAX_RETRIES,
)
from src.core.exceptions import (
    LLMConnectionError,
    LLMRateLimitError,
    LLMResponseError,
)
from src.core.types import JSONDict, Message, ToolCall

logger = structlog.get_logger(__name__)


class LLMClient:
    """
    Client for interacting with LLM providers via OpenRouter.
    Supports both sync and async operations with built-in error handling.
    """

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ):
        self.model = model or settings.default_model
        self.api_key = api_key or settings.openrouter_api_key
        self.base_url = base_url or settings.openrouter_base_url

        # Sync client
        self._sync_client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=LLM_TIMEOUT_SECONDS,
        )

        # Async client
        self._async_client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=LLM_TIMEOUT_SECONDS,
        )

    @retry(
        stop=stop_after_attempt(MAX_RETRIES),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LLMConnectionError, LLMRateLimitError)),
        reraise=True,
    )
    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
        response_format: dict[str, Any] | None = None,
        **kwargs,
    ) -> ChatCompletion:
        """
        Synchronous completion request.

        Args:
            messages: List of message dictionaries
            tools: Optional list of tool definitions
            tool_choice: Optional tool choice specification
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            response_format: Optional response format (e.g., JSON mode)
            **kwargs: Additional parameters passed to the API

        Returns:
            ChatCompletion object from the API
        """
        try:
            request_params = {
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                **kwargs,
            }

            if tools:
                request_params["tools"] = tools
            if tool_choice:
                request_params["tool_choice"] = tool_choice
            if response_format:
                request_params["response_format"] = response_format

            logger.debug(
                "LLM request",
                model=self.model,
                message_count=len(messages),
                has_tools=bool(tools),
            )

            response = self._sync_client.chat.completions.create(**request_params)

            logger.debug(
                "LLM response",
                model=self.model,
                usage=response.usage.model_dump() if response.usage else None,
            )

            return response

        except Exception as e:
            self._handle_error(e)

    @retry(
        stop=stop_after_attempt(MAX_RETRIES),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LLMConnectionError, LLMRateLimitError)),
        reraise=True,
    )
    async def acomplete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
        response_format: dict[str, Any] | None = None,
        **kwargs,
    ) -> ChatCompletion:
        """
        Asynchronous completion request.

        Args:
            messages: List of message dictionaries
            tools: Optional list of tool definitions
            tool_choice: Optional tool choice specification
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            response_format: Optional response format (e.g., JSON mode)
            **kwargs: Additional parameters passed to the API

        Returns:
            ChatCompletion object from the API
        """
        try:
            request_params = {
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                **kwargs,
            }

            if tools:
                request_params["tools"] = tools
            if tool_choice:
                request_params["tool_choice"] = tool_choice
            if response_format:
                request_params["response_format"] = response_format

            logger.debug(
                "LLM async request",
                model=self.model,
                message_count=len(messages),
                has_tools=bool(tools),
            )

            response = await self._async_client.chat.completions.create(**request_params)

            logger.debug(
                "LLM async response",
                model=self.model,
                usage=response.usage.model_dump() if response.usage else None,
            )

            return response

        except Exception as e:
            self._handle_error(e)

    async def astream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
        **kwargs,
    ) -> AsyncGenerator[ChatCompletionChunk, None]:
        """
        Asynchronous streaming completion.

        Args:
            messages: List of message dictionaries
            tools: Optional list of tool definitions
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            **kwargs: Additional parameters

        Yields:
            ChatCompletionChunk objects as they arrive
        """
        try:
            request_params = {
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "stream": True,
                **kwargs,
            }

            if tools:
                request_params["tools"] = tools

            stream = await self._async_client.chat.completions.create(**request_params)

            async for chunk in stream:
                yield chunk

        except Exception as e:
            self._handle_error(e)

    def _handle_error(self, error: Exception) -> None:
        """Handle and transform API errors into custom exceptions."""
        error_str = str(error).lower()

        if "rate limit" in error_str or "429" in str(error):
            logger.warning("LLM rate limit hit", error=str(error))
            raise LLMRateLimitError()
        elif "connection" in error_str or "timeout" in error_str:
            logger.error("LLM connection error", error=str(error))
            raise LLMConnectionError(str(error))
        else:
            logger.error("LLM error", error=str(error))
            raise LLMResponseError(str(error))

    def parse_tool_calls(self, response: ChatCompletion) -> list[ToolCall]:
        """
        Parse tool calls from a completion response.

        Args:
            response: ChatCompletion response

        Returns:
            List of ToolCall objects
        """
        tool_calls = []
        message = response.choices[0].message

        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    arguments = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    arguments = {"raw": tc.function.arguments}

                tool_calls.append(
                    ToolCall(
                        tool_name=tc.function.name,
                        arguments=arguments,
                    )
                )

        return tool_calls

    def get_content(self, response: ChatCompletion) -> str:
        """Extract text content from completion response."""
        return response.choices[0].message.content or ""

    def format_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        """Convert Message objects to API format."""
        return [{"role": m.role, "content": m.content} for m in messages]


class LLMClientFactory:
    """Factory for creating LLM clients with different configurations."""

    _instances: dict[str, LLMClient] = {}

    @classmethod
    def get_client(
        cls,
        model: str | None = None,
        cache_key: str | None = None,
    ) -> LLMClient:
        """
        Get or create an LLM client instance.

        Args:
            model: Model identifier
            cache_key: Optional key for caching instances

        Returns:
            LLMClient instance
        """
        key = cache_key or model or "default"

        if key not in cls._instances:
            cls._instances[key] = LLMClient(model=model)

        return cls._instances[key]

    @classmethod
    def clear_cache(cls) -> None:
        """Clear cached client instances."""
        cls._instances.clear()


# Convenience function
def get_llm_client(model: str | None = None) -> LLMClient:
    """Get an LLM client instance."""
    return LLMClientFactory.get_client(model=model)
