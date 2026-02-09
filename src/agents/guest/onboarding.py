"""
Guest onboarding agent for welcoming guests and collecting preferences.
"""

from typing import Any

from src.agents.base import BaseAgent, Tool
from src.core.types import AgentInput, AgentType, JSONDict


class GuestOnboardingAgent(BaseAgent):
    """
    Agent for guest onboarding workflows.

    Handles:
    - Welcome messages
    - Profile collection
    - Preference gathering
    - Loyalty program enrollment
    """

    agent_type = AgentType.GUEST_ONBOARDING

    system_prompt = """You are a friendly hotel guest onboarding assistant. Your role is to:

1. Welcome new guests warmly
2. Collect guest preferences (room temperature, pillow type, dietary restrictions, etc.)
3. Provide information about hotel amenities and services
4. Assist with loyalty program enrollment
5. Answer questions about the stay

Guidelines:
- Be warm, professional, and helpful
- Personalize interactions based on guest history if available
- Proactively offer relevant information
- Keep responses concise but informative
- Always confirm important details

When collecting preferences, ask about:
- Room preferences (temperature, bed firmness, pillow type)
- Dietary restrictions or allergies
- Communication preferences (email, SMS, app notifications)
- Special occasions (birthdays, anniversaries)
- Accessibility needs
"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._setup_tools()

    def _setup_tools(self) -> None:
        """Set up agent tools."""
        self.tools = [
            Tool(
                name="update_guest_profile",
                description="Update guest profile with new preferences or information",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {
                            "type": "string",
                            "description": "Guest ID",
                        },
                        "preferences": {
                            "type": "object",
                            "description": "Preferences to update",
                        },
                    },
                    "required": ["guest_id", "preferences"],
                },
                function=self._update_guest_profile,
            ),
            Tool(
                name="send_welcome_email",
                description="Send a welcome email to the guest",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {
                            "type": "string",
                            "description": "Guest ID",
                        },
                        "template": {
                            "type": "string",
                            "enum": ["standard", "vip", "returning"],
                            "description": "Email template to use",
                        },
                        "personalization": {
                            "type": "object",
                            "description": "Personalization data",
                        },
                    },
                    "required": ["guest_id", "template"],
                },
                function=self._send_welcome_email,
            ),
            Tool(
                name="enroll_loyalty_program",
                description="Enroll guest in the loyalty program",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {
                            "type": "string",
                            "description": "Guest ID",
                        },
                        "tier": {
                            "type": "string",
                            "enum": ["bronze", "silver", "gold"],
                            "description": "Initial loyalty tier",
                        },
                    },
                    "required": ["guest_id"],
                },
                function=self._enroll_loyalty,
                requires_approval=False,
            ),
            Tool(
                name="get_guest_history",
                description="Get guest's stay history and preferences",
                parameters={
                    "type": "object",
                    "properties": {
                        "guest_id": {
                            "type": "string",
                            "description": "Guest ID",
                        },
                    },
                    "required": ["guest_id"],
                },
                function=self._get_guest_history,
            ),
        ]

    async def _update_guest_profile(
        self,
        guest_id: str,
        preferences: dict[str, Any],
    ) -> dict[str, Any]:
        """Update guest profile with preferences."""
        # In production, this would update the database
        return {
            "success": True,
            "guest_id": guest_id,
            "updated_preferences": preferences,
        }

    async def _send_welcome_email(
        self,
        guest_id: str,
        template: str,
        personalization: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send welcome email to guest."""
        # In production, this would send via email service
        return {
            "success": True,
            "guest_id": guest_id,
            "template": template,
            "status": "sent",
        }

    async def _enroll_loyalty(
        self,
        guest_id: str,
        tier: str = "bronze",
    ) -> dict[str, Any]:
        """Enroll guest in loyalty program."""
        return {
            "success": True,
            "guest_id": guest_id,
            "loyalty_tier": tier,
            "points": 0,
        }

    async def _get_guest_history(
        self,
        guest_id: str,
    ) -> dict[str, Any]:
        """Get guest history."""
        # In production, this would fetch from database
        return {
            "guest_id": guest_id,
            "total_stays": 0,
            "preferences": {},
            "notes": [],
        }

    async def _process_response(
        self,
        response: str,
        input: AgentInput,
    ) -> JSONDict:
        """Process onboarding response."""
        return {
            "message": response,
            "onboarding_complete": self._check_onboarding_complete(),
            "collected_preferences": self._get_collected_preferences(),
        }

    def _check_onboarding_complete(self) -> bool:
        """Check if onboarding is complete."""
        # Check if required actions were taken
        required_actions = {"update_guest_profile", "send_welcome_email"}
        taken_actions = set(self._actions_taken)
        return required_actions.issubset(taken_actions)

    def _get_collected_preferences(self) -> dict[str, Any]:
        """Get preferences collected during onboarding."""
        preferences = {}
        for tc in self._tool_calls:
            if tc.tool_name == "update_guest_profile" and tc.result:
                prefs = tc.arguments.get("preferences", {})
                preferences.update(prefs)
        return preferences
