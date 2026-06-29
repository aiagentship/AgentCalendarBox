# AgentCalendarBox

A headless calendar application designed for autonomous agents. No UI - purely API-driven, CLI-accessible, and MCP/ACP-enabled.

## Features

- **Event Management**: Create, update, delete events via API
- **Conflict Resolution**: Detect and resolve scheduling conflicts
- **Multi-Agent Scheduling**: Agents negotiate availability across CRM, ERP, HR modules
- **MCP Layer**: Ingest requests from Slack, Teams, Email
- **ACP Layer**: Orchestrate autonomous agent workflows
- **Reminders & Notifications**: Push to Slack, Teams, Email
- **Audit Logging**: Immutable audit trail for compliance

## Quick Start

### Using Docker Compose

```bash
# Clone the repository
git clone <repo-url>
cd AgentCalendarBox

# Copy environment file
cp .env.example .env

# Start services
docker-compose up -d

# Run database migrations
docker-compose exec postgres psql -U postgres -d agentcalendar -f /docker-entrypoint-initdb.d/01_schema.sql
```

### Using Kubernetes

```bash
# Apply manifests
kubectl apply -f k8s/

# Check deployment
kubectl get pods -n agentcalendar
```

### Using Python

```bash
# Install dependencies
pip install -r requirements.txt

# Configure database (PostgreSQL 13+)
psql -U postgres -f db/schema.sql

# Run API server
python -m uvicorn main:app --reload

# Run background worker
python src/worker.py
```

## API Endpoints

### Events
- `POST /events/create` - Create event
- `GET /events/{id}` - Get event
- `PATCH /events/{id}` - Update event
- `DELETE /events/{id}` - Delete event
- `GET /events/` - List events

### Conflicts
- `POST /conflicts/resolve` - Resolve conflict
- `GET /conflicts/` - List conflicts

### Agents
- `GET /agents/` - List agents
- `POST /agents/availability` - Check availability
- `POST /agents/{id}/ping` - Heartbeat

### MCP
- `POST /mcp/slack` - Slack webhook
- `POST /mcp/email` - Email webhook
- `POST /mcp/teams` - Teams webhook

### ACP
- `POST /acp/schedule` - Execute scheduling workflow
- `POST /acp/resolve-conflicts` - Execute conflict resolution
- `POST /acp/monitor` - Monitor workflows

### Digest
- `POST /digest/` - Generate digest

### Health
- `GET /health` - Health check
- `GET /health/ready` - Readiness probe
- `GET /health/live` - Liveness probe

## CLI Commands

### agentcal (Event Management)

```bash
# Create event
agentcal create-event --title "Demo with ClientX" --time "2026-05-05T10:00"

# List events
agentcal list-events --date "2026-05-05"

# Delete event
agentcal delete-event --id "event123"

# Create recurring event
agentcal create-recurring --title "Weekly Sync" --interval weekly --start "2026-05-05"
```

### agentctl (ACP Orchestration)

```bash
# List agents
agentctl agent list

# Check availability
agentctl agent availability AgentCRMBox AgentHRBox --start "2026-05-05T10:00" --end "2026-05-05T11:00"

# Execute scheduling workflow
agentctl schedule --initiator AgentCRMBox --title "Demo" --time "2026-05-05T10:00"

# Resolve conflicts
agentctl resolve-conflicts --event-id "event123" --initiator AgentERP

# Monitor workflows
agentctl monitor

# Generate digest
agentctl digest --type daily
```

## MCP Layer (Multi-Channel Processing)

The MCP layer ingests scheduling requests from multiple channels:

- **Slack**: `POST /mcp/slack` - Process Slack messages
- **Email**: `POST /mcp/email` - Process email requests
- **Teams**: `POST /mcp/teams` - Process Teams messages

Example Slack message:
```
"Schedule demo with ClientX tomorrow at 10am"
```

Automatically creates event and responds in thread.

## ACP Layer (Agent Control Protocol)

The ACP layer orchestrates autonomous agent workflows:

### Scheduling Workflow
1. Receive request from initiator agent
2. Check availability of all participants
3. Detect conflicts
4. Create event
5. Notify participants

### Conflict Resolution Workflow
1. Identify conflicts
2. Analyze options
3. Suggest resolutions
4. Apply resolution (auto or manual)

## Database Schema

- `events` - Calendar events
- `agents` - Registered agents
- `agent_bookings` - Agent-event assignments
- `agent_availability` - Agent availability windows
- `conflicts` - Detected conflicts
- `notifications` - Pending notifications
- `digests` - Generated digests
- `audit_log` - Immutable audit trail
- `mcp_requests` - MCP processing log
- `acp_workflows` - ACP workflow tracking

## Configuration

See `.env.example` for all configuration options.

Key settings:
- `AGENTCAL_DATABASE_URL` - PostgreSQL connection
- `AGENTCAL_REDIS_URL` - Redis connection
- `AGENTCAL_SLACK_*` - Slack integration
- `AGENTCAL_EMAIL_*` - Email integration

## Architecture

```
                    +------------------+
                    |   External Apps  |
                    +--------+---------+
                             |
         +-------------------+-------------------+
         |                   |                   |
    +----v----+         +-----v-----+       +----v----+
    |  Slack  |         |   Email   |       |  Teams  |
    +----+----+         +-----+-----+       +----+----+
         |                   |                   |
         +-------------------+-------------------+
                             |
                    +--------v---------+
                    |    MCP Layer       |
                    +--------+---------+
                             |
                    +--------v---------+
                    |    FastAPI API     |
                    +--------+---------+
                             |
         +-------------------+-------------------+
         |                   |                   |
    +----v----+         +-----v-----+       +----v----+
    | Events  |         |  Agents   |       | Conflicts|
    +----+----+         +-----+-----+       +----+----+
         |                   |                   |
         +-------------------+-------------------+
                             |
                    +--------v---------+
                    |    PostgreSQL    |
                    +------------------+
                             |
                    +--------v---------+
                    |    ACP Layer     |
                    +------------------+
```

## License

MIT
