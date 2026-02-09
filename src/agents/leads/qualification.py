"""
Lead qualification agent for scoring and qualifying sales leads.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class LeadQualificationAgent(BaseAgent):
    """
    Agent for lead qualification workflows.

    Handles:
    - Lead scoring
    - Qualification assessment
    - Lead routing
    - Initial outreach
    """

    agent_type = AgentType.LEAD_QUALIFICATION

    system_prompt = """You are a lead qualification specialist. Your role is to:

1. Assess and score incoming leads based on fit and intent
2. Qualify leads using BANT criteria (Budget, Authority, Need, Timeline)
3. Route qualified leads to appropriate sales team members
4. Initiate appropriate outreach for different lead types

Scoring Criteria:
- Company size and industry fit
- Budget range vs. typical booking value
- Decision-making authority
- Stated timeline and urgency
- Engagement level (form fills, page views, etc.)

Lead Categories:
- HOT: High budget, immediate timeline, direct decision maker
- WARM: Good fit, exploring options, 1-3 month timeline
- NURTURE: Interested but long timeline or unclear budget
- UNQUALIFIED: Poor fit, no budget, or competitor

Guidelines:
- Be objective in scoring - don't inflate scores
- Document qualification reasoning
- Prioritize leads with clear buying signals
- Flag VIP or high-value leads for immediate attention
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="score_lead",
                description="Calculate lead score based on attributes",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "attributes": {
                            "type": "object",
                            "properties": {
                                "company_size": {"type": "string"},
                                "industry": {"type": "string"},
                                "budget_range": {"type": "string"},
                                "timeline": {"type": "string"},
                                "engagement_score": {"type": "integer"},
                            },
                        },
                    },
                    "required": ["lead_id", "attributes"],
                },
                function=self._score_lead,
            ),
            Tool(
                name="qualify_lead",
                description="Qualify lead using BANT criteria",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "bant": {
                            "type": "object",
                            "properties": {
                                "budget": {"type": "string"},
                                "authority": {"type": "string"},
                                "need": {"type": "string"},
                                "timeline": {"type": "string"},
                            },
                        },
                    },
                    "required": ["lead_id", "bant"],
                },
                function=self._qualify_lead,
            ),
            Tool(
                name="assign_lead",
                description="Assign lead to sales team member",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "assigned_to": {"type": "string"},
                        "priority": {
                            "type": "string",
                            "enum": ["hot", "warm", "nurture"],
                        },
                    },
                    "required": ["lead_id", "assigned_to", "priority"],
                },
                function=self._assign_lead,
            ),
            Tool(
                name="update_lead_status",
                description="Update lead status and stage",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "status": {
                            "type": "string",
                            "enum": ["new", "contacted", "qualified", "unqualified"],
                        },
                        "notes": {"type": "string"},
                    },
                    "required": ["lead_id", "status"],
                },
                function=self._update_lead_status,
            ),
            Tool(
                name="get_lead_info",
                description="Get lead information and history",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                    },
                    "required": ["lead_id"],
                },
                function=self._get_lead_info,
            ),
            Tool(
                name="add_lead_tag",
                description="Add a tag to the lead",
                parameters={
                    "type": "object",
                    "properties": {
                        "lead_id": {"type": "string"},
                        "tag": {"type": "string"},
                    },
                    "required": ["lead_id", "tag"],
                },
                function=self._add_lead_tag,
            ),
        ]

    async def _score_lead(
        self,
        lead_id: str,
        attributes: dict[str, Any],
    ) -> dict[str, Any]:
        """Score lead based on attributes."""
        # Scoring logic
        score = 0

        # Company size scoring
        size_scores = {"enterprise": 30, "mid-market": 20, "small": 10}
        score += size_scores.get(attributes.get("company_size", ""), 5)

        # Budget scoring
        budget_scores = {"high": 30, "medium": 20, "low": 10, "unknown": 5}
        score += budget_scores.get(attributes.get("budget_range", "unknown"), 5)

        # Timeline scoring
        timeline_scores = {"immediate": 25, "1-3_months": 15, "3-6_months": 10, "exploring": 5}
        score += timeline_scores.get(attributes.get("timeline", "exploring"), 5)

        # Engagement scoring
        engagement = attributes.get("engagement_score", 0)
        score += min(engagement, 15)

        return {
            "lead_id": lead_id,
            "score": score,
            "max_score": 100,
            "category": "hot" if score >= 70 else "warm" if score >= 40 else "nurture",
        }

    async def _qualify_lead(
        self,
        lead_id: str,
        bant: dict[str, Any],
    ) -> dict[str, Any]:
        """Qualify lead using BANT."""
        qualified_criteria = 0

        if bant.get("budget") in ["confirmed", "high"]:
            qualified_criteria += 1
        if bant.get("authority") in ["decision_maker", "influencer"]:
            qualified_criteria += 1
        if bant.get("need") in ["clear", "urgent"]:
            qualified_criteria += 1
        if bant.get("timeline") in ["immediate", "1-3_months"]:
            qualified_criteria += 1

        is_qualified = qualified_criteria >= 3

        return {
            "lead_id": lead_id,
            "is_qualified": is_qualified,
            "qualified_criteria": qualified_criteria,
            "bant_assessment": bant,
            "recommendation": "pursue" if is_qualified else "nurture",
        }

    async def _assign_lead(
        self,
        lead_id: str,
        assigned_to: str,
        priority: str,
    ) -> dict[str, Any]:
        """Assign lead to team member."""
        return {
            "success": True,
            "lead_id": lead_id,
            "assigned_to": assigned_to,
            "priority": priority,
            "assignment_date": "2024-03-15",
        }

    async def _update_lead_status(
        self,
        lead_id: str,
        status: str,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Update lead status."""
        return {
            "success": True,
            "lead_id": lead_id,
            "new_status": status,
            "notes": notes,
        }

    async def _get_lead_info(self, lead_id: str) -> dict[str, Any]:
        """Get lead information."""
        return {
            "lead_id": lead_id,
            "name": "Jane Smith",
            "email": "jane@company.com",
            "company": "Acme Corp",
            "source": "website",
            "score": 65,
            "status": "new",
            "created_at": "2024-03-14",
        }

    async def _add_lead_tag(
        self,
        lead_id: str,
        tag: str,
    ) -> dict[str, Any]:
        """Add tag to lead."""
        return {
            "success": True,
            "lead_id": lead_id,
            "tag_added": tag,
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process qualification response."""
        # Get scoring results
        score_result = None
        qualification_result = None

        for tc in self._tool_calls:
            if tc.tool_name == "score_lead" and tc.result:
                score_result = tc.result
            if tc.tool_name == "qualify_lead" and tc.result:
                qualification_result = tc.result

        return {
            "summary": response,
            "score": score_result,
            "qualification": qualification_result,
            "actions_taken": self._actions_taken,
        }
