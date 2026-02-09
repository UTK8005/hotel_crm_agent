"""
System-wide constants for the hotel CRM agentic system.
"""

# API Constants
API_V1_PREFIX = "/api/v1"
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# LLM Constants
DEFAULT_MAX_TOKENS = 4096
DEFAULT_TEMPERATURE = 0.7
DEFAULT_TOP_P = 0.9
MAX_RETRIES = 3
LLM_TIMEOUT_SECONDS = 60

# Agent Constants
AGENT_EXECUTION_TIMEOUT_SECONDS = 300
MAX_AGENT_ITERATIONS = 10
MAX_TOOL_CALLS_PER_TURN = 5

# Workflow Constants
WORKFLOW_CHECKPOINT_INTERVAL = 5
MAX_WORKFLOW_DURATION_HOURS = 24

# HITL Constants
DEFAULT_APPROVAL_TIMEOUT_SECONDS = 3600  # 1 hour
MAX_APPROVAL_TIMEOUT_SECONDS = 86400  # 24 hours
ESCALATION_REMINDER_INTERVALS = [300, 900, 1800]  # 5min, 15min, 30min

# Guardrail Constants
MAX_INPUT_LENGTH = 10000
MAX_OUTPUT_LENGTH = 50000
MIN_CONFIDENCE_THRESHOLD = 0.3
DEFAULT_CONFIDENCE_THRESHOLD = 0.7
HIGH_CONFIDENCE_THRESHOLD = 0.9

# Rate Limiting
DEFAULT_RATE_LIMIT_PER_MINUTE = 60
DEFAULT_RATE_LIMIT_BURST = 10
COST_BUDGET_WARNING_THRESHOLD = 0.8

# Resilience
CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = 60
CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS = 3
RETRY_INITIAL_DELAY = 1.0
RETRY_MAX_DELAY = 30.0
RETRY_EXPONENTIAL_BASE = 2

# Cache TTL (seconds)
CACHE_TTL_SHORT = 60
CACHE_TTL_MEDIUM = 300
CACHE_TTL_LONG = 3600
CACHE_TTL_DAY = 86400

# Database
DB_QUERY_TIMEOUT_SECONDS = 30
DB_CONNECTION_POOL_SIZE = 10
DB_MAX_OVERFLOW = 20

# Booking Lifecycle Stages
BOOKING_STAGES = {
    "pre_stay": {
        "triggers": ["booking_confirmed", "7_days_before", "1_day_before"],
        "actions": ["send_confirmation", "collect_preferences", "upsell_services"],
    },
    "in_stay": {
        "triggers": ["check_in", "daily_check", "guest_request"],
        "actions": ["welcome_message", "service_handling", "issue_resolution"],
    },
    "post_stay": {
        "triggers": ["check_out", "1_day_after", "7_days_after"],
        "actions": ["thank_you_message", "request_review", "loyalty_offer"],
    },
}

# Lead Scoring Weights
LEAD_SCORING = {
    "email_opened": 5,
    "link_clicked": 10,
    "form_submitted": 20,
    "demo_requested": 50,
    "pricing_viewed": 30,
    "contact_page": 15,
}

# Service Request Categories
SERVICE_CATEGORIES = [
    "housekeeping",
    "maintenance",
    "concierge",
    "room_service",
    "billing",
    "complaint",
    "special_request",
    "other",
]

# Escalation Rules
ESCALATION_RULES = {
    "complaint": {"auto_escalate": True, "priority": "high"},
    "billing": {"auto_escalate": False, "threshold_amount": 100},
    "maintenance": {"auto_escalate": False, "urgent_keywords": ["flood", "fire", "safety"]},
    "vip_guest": {"auto_escalate": True, "priority": "critical"},
}

# PII Types to Detect
PII_TYPES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "US_SSN",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
    "LOCATION",
    "DATE_TIME",
    "NRP",  # National Registration Number
    "MEDICAL_LICENSE",
    "IP_ADDRESS",
]

# Allowed Actions per Agent Type
AGENT_ALLOWED_ACTIONS = {
    "guest_onboarding": ["send_email", "send_sms", "update_guest_profile", "create_note"],
    "guest_communication": ["send_email", "send_sms", "create_ticket", "update_conversation"],
    "booking_pre_stay": [
        "send_confirmation",
        "update_preferences",
        "create_upsell",
        "schedule_reminder",
    ],
    "booking_in_stay": [
        "create_service_request",
        "send_message",
        "escalate_issue",
        "update_booking",
    ],
    "booking_post_stay": [
        "send_survey",
        "request_review",
        "create_loyalty_offer",
        "update_guest_score",
    ],
    "lead_qualification": ["update_lead_score", "assign_lead", "create_task", "add_tag"],
    "lead_followup": ["send_email", "schedule_call", "create_reminder", "update_stage"],
    "service_request": [
        "assign_staff",
        "update_status",
        "send_notification",
        "create_task",
    ],
    "service_escalation": [
        "escalate_to_manager",
        "create_urgent_ticket",
        "notify_department",
        "request_callback",
    ],
}
