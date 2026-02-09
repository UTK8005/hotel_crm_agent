# Hotel CRM & Booking Agentic System

A production-ready AI-powered system for automating CRM and hotel booking workflows using Python, LangGraph, and OpenRouter.

## Features

- **Multi-Agent Architecture**: Specialized AI agents for different hotel operations
- **Workflow Orchestration**: LangGraph-based stateful workflows
- **Human-in-the-Loop (HITL)**: Approval queues, escalation rules, and manual overrides
- **Guardrails**: Input/output validation, PII detection, rate limiting
- **Resilience**: Circuit breakers, retry with backoff, graceful degradation
- **Observability**: Structured logging, distributed tracing, Prometheus metrics
- **Integration Ready**: Adapters for CRM, PMS, Email (SendGrid), SMS (Twilio)

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         API Layer (FastAPI)                      │
├─────────────────────────────────────────────────────────────────┤
│                    Workflow Orchestration (LangGraph)            │
├───────────┬───────────┬───────────┬───────────┬─────────────────┤
│  Guest    │  Booking  │   Lead    │  Service  │      HITL       │
│  Agents   │  Agents   │  Agents   │  Agents   │    Manager      │
├───────────┴───────────┴───────────┴───────────┴─────────────────┤
│                         Guardrails Layer                         │
├─────────────────────────────────────────────────────────────────┤
│    LLM Client    │    Integrations    │    Resilience Layer     │
│   (OpenRouter)   │  (CRM/PMS/Notif)   │  (Circuit Breaker/Retry)│
├─────────────────────────────────────────────────────────────────┤
│              Database (PostgreSQL) │ Cache (Redis)              │
└─────────────────────────────────────────────────────────────────┘
```

## Agents

| Agent | Purpose |
|-------|---------|
| Guest Onboarding | Welcome guests, collect preferences, loyalty enrollment |
| Guest Communication | Multi-channel messaging (email, SMS, in-app) |
| Pre-Stay | Booking confirmations, upsells, preference collection |
| In-Stay | Service requests, complaints, real-time support |
| Post-Stay | Feedback collection, reviews, loyalty engagement |
| Lead Qualification | Score and qualify leads using BANT methodology |
| Lead Followup | Automated follow-up sequences |
| Service Request | Intake and route service requests |
| Service Escalation | Handle complex issues requiring manager attention |

## Workflows

- **Booking Lifecycle**: End-to-end guest journey from pre-arrival to post-checkout
- **Lead Management**: Qualification, routing, and nurturing pipeline
- **Service Request**: Request handling with automatic escalation

## Quick Start

### Prerequisites

- Docker & Docker Compose
- OpenRouter API key ([Get one here](https://openrouter.ai/))

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd hotel-crm-agent
   ```

2. **Configure environment**
   ```bash
   cp docker/.env.example docker/.env
   # Edit docker/.env and add your OPENROUTER_API_KEY
   ```

3. **Start services**
   ```bash
   make up
   ```

4. **Verify installation**
   ```bash
   curl http://localhost:8000/health
   ```

### Access Points

| Service | URL | Credentials |
|---------|-----|-------------|
| API | http://localhost:8000 | - |
| API Docs | http://localhost:8000/docs | - |
| Grafana | http://localhost:3000 | admin/admin |
| Prometheus | http://localhost:9090 | - |
| Jaeger UI | http://localhost:16686 | - |

## Development

### Local Setup (without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export OPENROUTER_API_KEY=your_key_here
export DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/hotel_crm
export REDIS_URL=redis://localhost:6379/0

# Run the API
uvicorn src.api.app:app --reload
```

### Running Tests

```bash
# All tests
make test

# Unit tests only
make test-unit

# Integration tests only
make test-integration
```

### Code Quality

```bash
# Lint code
make lint

# Format code
make format
```

## API Usage

### Execute an Agent

```bash
curl -X POST http://localhost:8000/api/v1/agents/execute \
  -H "Content-Type: application/json" \
  -d '{
    "agent_type": "guest_onboarding",
    "message": "Hello, I just made a reservation",
    "guest_id": "guest-123"
  }'
```

### Start a Workflow

```bash
curl -X POST http://localhost:8000/api/v1/workflows/start \
  -H "Content-Type: application/json" \
  -d '{
    "workflow_type": "booking_lifecycle",
    "booking_id": "booking-456",
    "guest_id": "guest-123"
  }'
```

### List Pending Approvals (HITL)

```bash
curl http://localhost:8000/api/v1/hitl/pending
```

### Approve an Action

```bash
curl -X POST http://localhost:8000/api/v1/hitl/pending/{approval_id}/decide \
  -H "Content-Type: application/json" \
  -d '{
    "decision": "approved",
    "reviewer_id": "manager-001",
    "reason": "Verified guest request"
  }'
```

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `ENVIRONMENT` | Environment (development/staging/production) | development |
| `DEBUG` | Enable debug mode | true |
| `OPENROUTER_API_KEY` | OpenRouter API key | - |
| `OPENROUTER_MODEL` | LLM model to use | anthropic/claude-3.5-sonnet |
| `DATABASE_URL` | PostgreSQL connection string | - |
| `REDIS_URL` | Redis connection string | - |
| `SENDGRID_API_KEY` | SendGrid API key (optional) | - |
| `TWILIO_ACCOUNT_SID` | Twilio account SID (optional) | - |

### Guardrails Configuration

Guardrails can be configured in `src/core/constants.py`:

- **Rate Limits**: Requests per minute/hour/day
- **Action Budgets**: Maximum actions per agent session
- **Allowed Actions**: Whitelist of permitted tool calls
- **PII Patterns**: Regex patterns for sensitive data detection

### HITL Escalation Rules

Configure escalation triggers in `src/hitl/escalation.py`:

- Low confidence scores (< threshold)
- High-value actions (refunds, VIP guests)
- Sensitive operations (cancellations, complaints)
- Anomaly detection patterns

## Project Structure

```
hotel-crm-agent/
├── docker/                     # Docker configuration
│   ├── Dockerfile.api          # API service image
│   ├── Dockerfile.worker       # Celery worker image
│   ├── docker-compose.yml      # Service orchestration
│   └── grafana/                # Grafana provisioning
├── src/
│   ├── core/                   # Core infrastructure
│   │   ├── config.py           # Pydantic settings
│   │   ├── exceptions.py       # Exception hierarchy
│   │   ├── llm.py              # OpenRouter client
│   │   └── types.py            # Type definitions
│   ├── db/                     # Database layer
│   │   ├── models.py           # SQLAlchemy models
│   │   └── repositories.py     # Data access layer
│   ├── agents/                 # AI agents
│   │   ├── base.py             # Base agent class
│   │   ├── guest/              # Guest-related agents
│   │   ├── booking/            # Booking lifecycle agents
│   │   ├── leads/              # Lead management agents
│   │   └── service/            # Service request agents
│   ├── workflows/              # LangGraph workflows
│   ├── guardrails/             # Safety guardrails
│   ├── hitl/                   # Human-in-the-loop
│   ├── resilience/             # Fault tolerance
│   ├── observability/          # Logging, tracing, metrics
│   ├── integrations/           # External system adapters
│   └── api/                    # FastAPI application
├── tests/                      # Test suite
├── Makefile                    # Development commands
├── requirements.txt            # Python dependencies
└── pyproject.toml              # Project configuration
```

## Extending the System

### Adding a New Agent

1. Create agent file in appropriate directory:
   ```python
   # src/agents/custom/my_agent.py
   from src.agents.base import BaseAgent, Tool
   from src.core.types import AgentType

   class MyCustomAgent(BaseAgent):
       agent_type = AgentType.CUSTOM
       system_prompt = "Your agent instructions..."

       def _setup_tools(self):
           self.tools = [
               Tool(name="my_tool", ...)
           ]
   ```

2. Register in `src/core/types.py`:
   ```python
   class AgentType(str, Enum):
       CUSTOM = "custom"
   ```

3. Add to registry in `src/agents/registry.py`

### Adding a New Integration

1. Create adapter in `src/integrations/`:
   ```python
   from src.integrations.base import BaseAdapter

   class MyServiceAdapter(BaseAdapter):
       async def fetch(self, entity, filters):
           ...
   ```

2. Export in `src/integrations/__init__.py`

## Monitoring

### Key Metrics

- `agent_execution_total` - Agent execution count by type and status
- `agent_execution_duration_seconds` - Agent execution latency
- `llm_request_total` - LLM API calls by model and status
- `llm_tokens_total` - Token usage (prompt/completion)
- `workflow_execution_total` - Workflow completions by type
- `hitl_approval_total` - HITL decisions by action type

### Alerting

Configure alerts in Prometheus/Grafana for:
- High agent error rates
- LLM API latency spikes
- Circuit breaker state changes
- HITL queue backlog

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## Support

For issues and feature requests, please use the GitHub issue tracker.
