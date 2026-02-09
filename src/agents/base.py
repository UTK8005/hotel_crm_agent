"""
Base agent class with built-in guardrails, observability, and HITL support.
"""

import time
from abc import ABC, abstractmethod
from typing import Any, Callable
from uuid import uuid4

import structlog

from src.core.config import settings
from src.core.constants import (
    AGENT_EXECUTION_TIMEOUT_SECONDS,
    DEFAULT_CONFIDENCE_THRESHOLD,
    MAX_AGENT_ITERATIONS,
    MAX_TOOL_CALLS_PER_TURN,
)
from src.core.exceptions import (
    AgentExecutionError,
    AgentTimeoutError,
    ApprovalRequiredError,
)
from src.core.llm import LLMClient, get_llm_client
from src.core.types import (
    AgentInput,
    AgentOutput,
    AgentType,
    JSONDict,
    Message,
    Priority,
    ToolCall,
)
from src.guardrails import GuardrailsManager, guardrails_manager
from src.hitl import approval_queue, escalation_manager, should_escalate
from src.observability import get_logger, metrics, trace_agent
from src.resilience import retry, with_timeout

logger = get_logger(__name__)


class Tool:
    """Represents a tool that an agent can use."""

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        function: Callable[..., Any],
        requires_approval: bool = False,
    ):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.function = function
        self.requires_approval = requires_approval

    def to_openai_format(self) -> dict[str, Any]:
        """Convert to OpenAI function calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    async def execute(self, **kwargs) -> Any:
        """Execute the tool function."""
        import asyncio

        if asyncio.iscoroutinefunction(self.function):
            return await self.function(**kwargs)
        return self.function(**kwargs)


class BaseAgent(ABC):
    """
    Base class for all agents in the system.

    Provides:
    - LLM interaction with OpenRouter
    - Built-in guardrails
    - Observability (logging, tracing, metrics)
    - HITL integration (approvals, escalation)
    - Resilience (retries, timeouts)
    """

    agent_type: AgentType
    system_prompt: str = ""
    tools: list[Tool] = []

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        guardrails: GuardrailsManager | None = None,
        model: str | None = None,
    ):
        self.llm = llm_client or get_llm_client(model)
        self.guardrails = guardrails or guardrails_manager
        self.agent_id = str(uuid4())

        # Execution state
        self._messages: list[dict[str, Any]] = []
        self._tool_calls: list[ToolCall] = []
        self._actions_taken: list[str] = []

    @property
    def name(self) -> str:
        """Get agent name."""
        return self.agent_type.value

    def _build_system_message(self, context: JSONDict) -> str:
        """Build system message with context."""
        system = self.system_prompt

        if context:
            system += "\n\nContext:\n"
            for key, value in context.items():
                system += f"- {key}: {value}\n"

        return system

    def _get_tools_schema(self) -> list[dict[str, Any]] | None:
        """Get tools in OpenAI format."""
        if not self.tools:
            return None
        return [tool.to_openai_format() for tool in self.tools]

    def _get_tool(self, name: str) -> Tool | None:
        """Get tool by name."""
        for tool in self.tools:
            if tool.name == name:
                return tool
        return None

    async def _execute_tool(
        self,
        tool: Tool,
        arguments: dict[str, Any],
        workflow_id: str | None = None,
    ) -> Any:
        """Execute a tool with approval check."""
        # Check if tool requires approval
        if tool.requires_approval:
            await approval_queue.request_approval(
                action=tool.name,
                description=f"Execute tool: {tool.name}",
                context={"arguments": arguments},
                requester_agent=self.name,
                workflow_id=workflow_id,
                priority=Priority.MEDIUM,
                wait=True,
            )

        # Execute tool
        logger.info(
            "Executing tool",
            tool=tool.name,
            agent=self.name,
        )

        result = await tool.execute(**arguments)

        self._actions_taken.append(tool.name)
        return result

    @trace_agent(agent_type="base")
    async def execute(
        self,
        input: AgentInput,
        user_message: str | None = None,
    ) -> AgentOutput:
        """
        Execute the agent.

        Args:
            input: Agent input data
            user_message: Optional user message to process

        Returns:
            AgentOutput with results
        """
        start_time = time.perf_counter()
        self._messages = []
        self._tool_calls = []
        self._actions_taken = []

        try:
            # Validate input
            guardrail_result = self.guardrails.check_input(
                input.model_dump() if hasattr(input, "model_dump") else input
            )
            if not guardrail_result.passed:
                return AgentOutput(
                    success=False,
                    error="; ".join(guardrail_result.errors),
                )

            # Build messages
            system_message = self._build_system_message(input.context)
            self._messages.append({"role": "system", "content": system_message})

            if user_message:
                self._messages.append({"role": "user", "content": user_message})

            # Run agent loop
            result = await self._run_agent_loop(input)

            # Validate output
            output_result = self.guardrails.check_output(result)
            confidence = output_result.confidence_adjustment

            # Check for escalation
            if should_escalate(confidence, context=input.context):
                escalation_manager.auto_escalate(
                    context={
                        "confidence": confidence,
                        "agent": self.name,
                        "result": result,
                        **input.context,
                    },
                    source_agent=self.name,
                )

            # Record metrics
            duration = time.perf_counter() - start_time
            metrics.record_agent_execution(
                agent_type=self.name,
                success=True,
                duration_seconds=duration,
                confidence=confidence,
            )

            return AgentOutput(
                success=True,
                result=result,
                actions_taken=self._actions_taken,
                confidence=confidence,
                requires_approval=confidence < DEFAULT_CONFIDENCE_THRESHOLD,
                approval_reason="Low confidence" if confidence < DEFAULT_CONFIDENCE_THRESHOLD else None,
            )

        except ApprovalRequiredError as e:
            logger.info(
                "Approval required",
                agent=self.name,
                approval_id=e.details.get("approval_id"),
            )
            return AgentOutput(
                success=False,
                requires_approval=True,
                approval_reason=str(e),
                error=str(e),
            )

        except Exception as e:
            duration = time.perf_counter() - start_time
            metrics.record_agent_execution(
                agent_type=self.name,
                success=False,
                duration_seconds=duration,
            )

            logger.error(
                "Agent execution failed",
                agent=self.name,
                error=str(e),
            )

            return AgentOutput(
                success=False,
                error=str(e),
                actions_taken=self._actions_taken,
            )

    async def _run_agent_loop(self, input: AgentInput) -> JSONDict:
        """
        Run the agent's main loop.

        Handles tool calling and multi-turn conversations.
        """
        iterations = 0

        while iterations < MAX_AGENT_ITERATIONS:
            iterations += 1

            # Get LLM response
            response = await self.llm.acomplete(
                messages=self._messages,
                tools=self._get_tools_schema(),
            )

            message = response.choices[0].message

            # Add assistant message to history
            self._messages.append({
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in (message.tool_calls or [])
                ],
            })

            # Check for tool calls
            if message.tool_calls:
                tool_results = await self._handle_tool_calls(
                    message.tool_calls,
                    input.workflow_id,
                )

                # Add tool results to messages
                for tc, result in tool_results:
                    self._messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": str(result),
                    })

                # Continue loop if we haven't exceeded tool call limit
                if len(message.tool_calls) < MAX_TOOL_CALLS_PER_TURN:
                    continue

            # No tool calls or max tools reached - process final response
            return await self._process_response(message.content or "", input)

        raise AgentExecutionError("Max iterations exceeded")

    async def _handle_tool_calls(
        self,
        tool_calls: list,
        workflow_id: str | None,
    ) -> list[tuple[Any, Any]]:
        """Handle tool calls from LLM response."""
        import json

        results = []

        for tc in tool_calls:
            tool = self._get_tool(tc.function.name)
            if not tool:
                results.append((tc, f"Unknown tool: {tc.function.name}"))
                continue

            try:
                arguments = json.loads(tc.function.arguments)
                result = await self._execute_tool(tool, arguments, workflow_id)

                self._tool_calls.append(ToolCall(
                    tool_name=tc.function.name,
                    arguments=arguments,
                    result=result,
                ))

                results.append((tc, result))

            except Exception as e:
                logger.error(
                    "Tool execution failed",
                    tool=tc.function.name,
                    error=str(e),
                )
                self._tool_calls.append(ToolCall(
                    tool_name=tc.function.name,
                    arguments={},
                    error=str(e),
                ))
                results.append((tc, f"Error: {str(e)}"))

        return results

    @abstractmethod
    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """
        Process the final LLM response.

        Override in subclasses to implement specific response handling.
        """
        pass

    def add_tool(self, tool: Tool) -> None:
        """Add a tool to the agent."""
        self.tools.append(tool)

    def remove_tool(self, name: str) -> None:
        """Remove a tool from the agent."""
        self.tools = [t for t in self.tools if t.name != name]


class SimpleAgent(BaseAgent):
    """
    Simple agent that returns LLM response as result.
    """

    agent_type = AgentType.GUEST_COMMUNICATION

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        return {"response": response}


class StructuredAgent(BaseAgent):
    """
    Agent that returns structured JSON output.
    """

    output_schema: dict[str, Any] = {}

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        import json

        # Try to parse as JSON
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            # Return as text if not valid JSON
            return {"text": response}
