"""
Base workflow classes for LangGraph-based orchestration.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, TypedDict
from uuid import uuid4

import structlog
from langgraph.graph import END, StateGraph

from src.core.types import Priority, WorkflowStatus
from src.hitl import approval_queue
from src.observability import get_logger, metrics

logger = get_logger(__name__)


class WorkflowState(TypedDict, total=False):
    """Base state for all workflows."""

    workflow_id: str
    session_id: str
    status: str
    current_node: str
    previous_nodes: list[str]
    data: dict[str, Any]
    errors: list[str]
    started_at: str
    updated_at: str
    metadata: dict[str, Any]


@dataclass
class WorkflowConfig:
    """Configuration for workflows."""

    name: str
    description: str = ""
    max_iterations: int = 10
    timeout_seconds: int = 300
    enable_hitl: bool = True
    enable_checkpointing: bool = True


class BaseWorkflow(ABC):
    """
    Base class for LangGraph workflows.
    """

    config: WorkflowConfig

    def __init__(self, config: WorkflowConfig | None = None):
        self.config = config or self._default_config()
        self._graph: StateGraph | None = None
        self._compiled = None

    @abstractmethod
    def _default_config(self) -> WorkflowConfig:
        """Return default workflow configuration."""
        pass

    @abstractmethod
    def build(self) -> StateGraph:
        """Build the workflow graph."""
        pass

    def compile(self):
        """Compile the workflow for execution."""
        if self._compiled is None:
            self._graph = self.build()
            self._compiled = self._graph.compile()
        return self._compiled

    def create_initial_state(
        self,
        session_id: str,
        data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowState:
        """Create initial workflow state."""
        return WorkflowState(
            workflow_id=str(uuid4()),
            session_id=session_id,
            status=WorkflowStatus.PENDING.value,
            current_node="start",
            previous_nodes=[],
            data=data or {},
            errors=[],
            started_at=datetime.utcnow().isoformat(),
            updated_at=datetime.utcnow().isoformat(),
            metadata=metadata or {},
        )

    async def run(
        self,
        session_id: str,
        data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowState:
        """
        Run the workflow.

        Args:
            session_id: Session identifier
            data: Initial workflow data
            metadata: Additional metadata

        Returns:
            Final workflow state
        """
        import time

        start_time = time.perf_counter()
        initial_state = self.create_initial_state(session_id, data, metadata)

        logger.info(
            "Workflow started",
            workflow_id=initial_state["workflow_id"],
            workflow_type=self.config.name,
        )

        try:
            compiled = self.compile()

            # Run workflow
            final_state = await compiled.ainvoke(initial_state)

            # Update status
            final_state["status"] = WorkflowStatus.COMPLETED.value
            final_state["updated_at"] = datetime.utcnow().isoformat()

            # Record metrics
            duration = time.perf_counter() - start_time
            metrics.record_workflow_execution(
                workflow_type=self.config.name,
                status="completed",
                duration_seconds=duration,
            )

            logger.info(
                "Workflow completed",
                workflow_id=initial_state["workflow_id"],
                duration=duration,
            )

            return final_state

        except Exception as e:
            duration = time.perf_counter() - start_time
            metrics.record_workflow_execution(
                workflow_type=self.config.name,
                status="failed",
                duration_seconds=duration,
            )

            logger.error(
                "Workflow failed",
                workflow_id=initial_state["workflow_id"],
                error=str(e),
            )

            initial_state["status"] = WorkflowStatus.FAILED.value
            initial_state["errors"].append(str(e))
            return initial_state


def create_node(
    name: str,
    func: Callable[[WorkflowState], WorkflowState],
) -> Callable[[WorkflowState], WorkflowState]:
    """
    Create a workflow node with logging and error handling.
    """

    async def wrapper(state: WorkflowState) -> WorkflowState:
        logger.debug(
            "Entering node",
            node=name,
            workflow_id=state.get("workflow_id"),
        )

        try:
            # Track node
            state["previous_nodes"].append(state.get("current_node", ""))
            state["current_node"] = name
            state["updated_at"] = datetime.utcnow().isoformat()

            # Execute node
            import asyncio

            if asyncio.iscoroutinefunction(func):
                result = await func(state)
            else:
                result = func(state)

            return result

        except Exception as e:
            logger.error(
                "Node failed",
                node=name,
                workflow_id=state.get("workflow_id"),
                error=str(e),
            )
            state["errors"].append(f"Node '{name}' failed: {str(e)}")
            return state

    return wrapper


async def hitl_node(
    state: WorkflowState,
    action: str,
    description: str,
    priority: Priority = Priority.MEDIUM,
) -> WorkflowState:
    """
    HITL node that pauses workflow for human approval.
    """
    try:
        approval = await approval_queue.request_approval(
            action=action,
            description=description,
            context=state.get("data", {}),
            requester_agent=f"workflow:{state.get('workflow_id')}",
            workflow_id=state.get("workflow_id"),
            priority=priority,
            wait=True,
        )

        state["data"]["hitl_approved"] = True
        state["data"]["hitl_approval_id"] = approval.id

    except Exception as e:
        state["data"]["hitl_approved"] = False
        state["data"]["hitl_error"] = str(e)
        state["errors"].append(f"HITL approval failed: {str(e)}")

    return state


def should_continue(state: WorkflowState) -> str:
    """Default routing function - continue or end based on errors."""
    if state.get("errors"):
        return "error"
    return "continue"
