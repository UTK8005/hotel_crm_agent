"""
Celery application configuration.
"""

from celery import Celery

from src.core.config import settings

# Create Celery app
celery_app = Celery(
    "hotel_crm_agent",
    broker=settings.redis_url or "redis://localhost:6379/0",
    backend=settings.redis_url or "redis://localhost:6379/0",
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max
    task_soft_time_limit=3300,  # 55 minute soft limit
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    result_expires=86400,  # Results expire after 1 day
)

# Auto-discover tasks
celery_app.autodiscover_tasks([
    "src.workflows",
    "src.agents",
])


@celery_app.task(bind=True)
def run_workflow(self, workflow_type: str, context: dict):
    """
    Run a workflow as a Celery task.
    """
    import asyncio
    from src.workflows.booking_lifecycle import BookingLifecycleWorkflow
    from src.workflows.lead_management import LeadManagementWorkflow
    from src.workflows.service_request import ServiceRequestWorkflow
    from src.core.types import WorkflowContext

    WORKFLOW_MAP = {
        "booking_lifecycle": BookingLifecycleWorkflow,
        "lead_management": LeadManagementWorkflow,
        "service_request": ServiceRequestWorkflow,
    }

    workflow_class = WORKFLOW_MAP.get(workflow_type)
    if not workflow_class:
        raise ValueError(f"Unknown workflow type: {workflow_type}")

    workflow = workflow_class()
    workflow_context = WorkflowContext(**context)

    # Run async workflow
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        graph = workflow.build()
        initial_state = {
            "context": workflow_context,
            "messages": [],
            "current_stage": "start",
            "requires_hitl": False,
        }
        result = loop.run_until_complete(graph.ainvoke(initial_state))
        return result
    finally:
        loop.close()


@celery_app.task(bind=True)
def run_agent(self, agent_type: str, input_data: dict, message: str):
    """
    Run an agent as a Celery task.
    """
    import asyncio
    from src.agents.registry import AgentRegistry
    from src.core.types import AgentType, AgentInput

    registry = AgentRegistry()
    agent = registry.get_agent(AgentType(agent_type))
    agent_input = AgentInput(**input_data)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(agent.execute(agent_input, user_message=message))
        return result.model_dump()
    finally:
        loop.close()
