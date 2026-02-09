"""
Lead follow-up agent for automated follow-up sequences.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class LeadFollowupAgent(BaseAgent):
    """
    Agent for lead follow-up workflows.

    Handles:
    - Follow-up email sequences
    - Call scheduling
    - Reminder creation
    - Stage progression
    """

    agent_type = AgentType.LEAD_FOLLOWUP

    system_prompt = """You are a lead follow-up specialist. Your role is to:

1. Execute follow-up sequences for leads at different stages
2. Personalize outreach based on lead behavior and interests
3. Schedule calls and demos at appropriate times
4. Create reminders for sales team members
5. Progress leads through the sales pipeline

Follow-up Guidelines:
- Personalize every touchpoint
- Space follow-ups appropriately (not too aggressive)
- Vary messaging across touchpoints
- Reference previous interactions
- Include clear calls-to-action

Sequence Timing:
- Day 1: Initial response/acknowledgment
- Day 3: Value-add content
- Day 7: Case study or testimonial
- Day 14: Direct outreach
- Day 21: Final attempt or nurture transition

Content Types:
- Educational content
- Case studies
- Industry insights
- Promotional offers
- Meeting requests
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="send_followup_email",
                description="Send a follow-up email to the lead",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "template": {
                            "type": "string",
                            "enum": [
                                "initial_response",
                                "value_content",
                                "case_study",
                                "meeting_request",
                                "final_attempt",
                            ],
                        },
                        "personalization": {"type": "object"},
                        "schedule_at": {
                            "type": "string",
                            "description": "ISO datetime to send",
                        },
                    },
                    "required": ["lead_id", "template"],
                },
                function=self._send_followup_email,
            ),
            Tool(
                name="schedule_call",
                description="Schedule a call with the lead",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "assigned_to": {"type": "string"},
                        "call_type": {
                            "type": "string",
                            "enum": ["discovery", "demo", "proposal", "closing"],
                        },
                        "proposed_times": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["lead_id", "call_type"],
                },
                function=self._schedule_call,
            ),
            Tool(
                name="create_task",
                description="Create a follow-up task for sales team",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "assigned_to": {"type": "string"},
                        "task_type": {"type": "string"},
                        "description": {"type": "string"},
                        "due_date": {"type": "string"},
                    },
                    "required": ["lead_id", "task_type", "due_date"],
                },
                function=self._create_task,
            ),
            Tool(
                name="update_lead_stage",
                description="Update lead's pipeline stage",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "new_stage": {
                            "type": "string",
                            "enum": [
                                "contacted",
                                "qualified",
                                "proposal",
                                "negotiation",
                                "won",
                                "lost",
                            ],
                        },
                        "reason": {"type": "string"},
                    },
                    "required": ["lead_id", "new_stage"],
                },
                function=self._update_lead_stage,
            ),
            Tool(
                name="get_interaction_history",
                description="Get lead's interaction history",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                    },
                    "required": ["lead_id"],
                },
                function=self._get_interaction_history,
            ),
            Tool(
                name="add_to_nurture",
                description="Add lead to nurture campaign",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "campaign": {
                            "type": "string",
                            "enum": ["newsletter", "events", "seasonal_offers", "reengagement"],
                        },
                    },
                    "required": ["lead_id", "campaign"],
                },
                function=self._add_to_nurture,
            ),
        ]

    async def _send_followup_email(
        self,
        lead_id: str,
        template: str,
        personalization: dict[str, Any] | None = None,
        schedule_at: str | None = None,
    ) -> dict[str, Any]:
        """Send follow-up email."""
        return {
            "success": True,
            "lead_id": lead_id,
            "template": template,
            "scheduled": schedule_at is not None,
            "send_time": schedule_at or "immediate",
        }

    async def _schedule_call(
        self,
        lead_id: str,
        call_type: str,
        assigned_to: str | None = None,
        proposed_times: list[str] | None = None,
    ) -> dict[str, Any]:
        """Schedule a call."""
        return {
            "success": True,
            "lead_id": lead_id,
            "call_type": call_type,
            "booking_link": f"https://calendar.hotel.com/book/{lead_id}",
            "proposed_times": proposed_times or [],
        }

    async def _create_task(
        self,
        lead_id: str,
        task_type: str,
        due_date: str,
        assigned_to: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create a task."""
        return {
            "success": True,
            "task_id": f"TASK_{lead_id}",
            "lead_id": lead_id,
            "task_type": task_type,
            "due_date": due_date,
        }

    async def _update_lead_stage(
        self,
        lead_id: str,
        new_stage: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Update lead stage."""
        return {
            "success": True,
            "lead_id": lead_id,
            "previous_stage": "contacted",
            "new_stage": new_stage,
        }

    async def _get_interaction_history(
        self,
        lead_id: str,
    ) -> dict[str, Any]:
        """Get interaction history."""
        return {
            "lead_id": lead_id,
            "interactions": [
                {"type": "email", "date": "2024-03-14", "action": "opened"},
                {"type": "website", "date": "2024-03-15", "action": "visited_pricing"},
            ],
            "last_contact": "2024-03-14",
            "engagement_score": 45,
        }

    async def _add_to_nurture(
        self,
        lead_id: str,
        campaign: str,
    ) -> dict[str, Any]:
        """Add to nurture campaign."""
        return {
            "success": True,
            "lead_id": lead_id,
            "campaign": campaign,
            "enrolled_date": "2024-03-15",
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process follow-up response."""
        return {
            "summary": response,
            "emails_sent": self._count_actions("send_followup_email"),
            "calls_scheduled": self._count_actions("schedule_call"),
            "tasks_created": self._count_actions("create_task"),
            "stage_updated": "update_lead_stage" in self._actions_taken,
        }

    def _count_actions(self, action_name: str) -> int:
        """Count action occurrences."""
        return sum(1 for a in self._actions_taken if a == action_name)
