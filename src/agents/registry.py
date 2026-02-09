"""
Agent registry for managing and instantiating agents.
"""

from typing import Type

import structlog

from src.agents.base import BaseAgent
from src.core.exceptions import AgentNotFoundError
from src.core.types import AgentType

logger = structlog.get_logger(__name__)


class AgentRegistry:
    """
    Registry for managing agent types and instances.
    """

    _agents: dict[AgentType, Type[BaseAgent]] = {}
    _instances: dict[str, BaseAgent] = {}

    @classmethod
    def register(cls, agent_type: AgentType, agent_class: Type[BaseAgent]) -> None:
        """Register an agent class for a type."""
        cls._agents[agent_type] = agent_class
        logger.info("Agent registered", agent_type=agent_type.value)

    @classmethod
    def get_class(cls, agent_type: AgentType) -> Type[BaseAgent]:
        """Get agent class by type."""
        if agent_type not in cls._agents:
            raise AgentNotFoundError(agent_type.value)
        return cls._agents[agent_type]

    @classmethod
    def create(cls, agent_type: AgentType, **kwargs) -> BaseAgent:
        """Create a new agent instance."""
        agent_class = cls.get_class(agent_type)
        return agent_class(**kwargs)

    @classmethod
    def get_or_create(
        cls,
        agent_type: AgentType,
        instance_key: str | None = None,
        **kwargs,
    ) -> BaseAgent:
        """Get cached instance or create new one."""
        key = instance_key or agent_type.value

        if key not in cls._instances:
            cls._instances[key] = cls.create(agent_type, **kwargs)

        return cls._instances[key]

    @classmethod
    def list_agents(cls) -> list[AgentType]:
        """List all registered agent types."""
        return list(cls._agents.keys())

    @classmethod
    def clear_instances(cls) -> None:
        """Clear cached instances."""
        cls._instances.clear()


def register_all_agents() -> None:
    """Register all available agents."""
    from src.agents.booking.in_stay import InStayAgent
    from src.agents.booking.post_stay import PostStayAgent
    from src.agents.booking.pre_stay import PreStayAgent
    from src.agents.guest.communication import GuestCommunicationAgent
    from src.agents.guest.onboarding import GuestOnboardingAgent
    from src.agents.leads.followup import LeadFollowupAgent
    from src.agents.leads.qualification import LeadQualificationAgent
    from src.agents.service.escalation import ServiceEscalationAgent
    from src.agents.service.request_handler import ServiceRequestAgent

    AgentRegistry.register(AgentType.GUEST_ONBOARDING, GuestOnboardingAgent)
    AgentRegistry.register(AgentType.GUEST_COMMUNICATION, GuestCommunicationAgent)
    AgentRegistry.register(AgentType.BOOKING_PRE_STAY, PreStayAgent)
    AgentRegistry.register(AgentType.BOOKING_IN_STAY, InStayAgent)
    AgentRegistry.register(AgentType.BOOKING_POST_STAY, PostStayAgent)
    AgentRegistry.register(AgentType.LEAD_QUALIFICATION, LeadQualificationAgent)
    AgentRegistry.register(AgentType.LEAD_FOLLOWUP, LeadFollowupAgent)
    AgentRegistry.register(AgentType.SERVICE_REQUEST, ServiceRequestAgent)
    AgentRegistry.register(AgentType.SERVICE_ESCALATION, ServiceEscalationAgent)

    logger.info("All agents registered", count=len(AgentRegistry.list_agents()))


def get_agent(agent_type: AgentType, **kwargs) -> BaseAgent:
    """Convenience function to get an agent."""
    return AgentRegistry.get_or_create(agent_type, **kwargs)
