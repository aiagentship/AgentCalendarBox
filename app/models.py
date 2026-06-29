"""
AgentCalendarBox - Pydantic Models
================================
Data validation and serialization models for the calendar system.
"""

from datetime import datetime, time
from enum import Enum
from typing import Optional, List, Dict, Any, Union
from uuid import UUID

from pydantic import BaseModel, Field, validator, ConfigDict


# =====================================================
# ENUMS
# =====================================================

class EventStatus(str, Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class EventType(str, Enum):
    MEETING = "meeting"
    DEMO = "demo"
    REVIEW = "review"
    STANDUP = "standup"
    INTERVIEW = "interview"
    ONE_ON_ONE = "one_on_one"
    WORKSHOP = "workshop"
    OTHER = "other"


class RecurrenceInterval(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"
    CUSTOM = "custom"


class NotificationType(str, Enum):
    EMAIL = "email"
    SLACK = "slack"
    TEAMS = "teams"
    WEBHOOK = "webhook"
    SMS = "sms"


class SourceChannel(str, Enum):
    MANUAL = "manual"
    API = "api"
    CLI = "cli"
    SLACK = "slack"
    TEAMS = "teams"
    EMAIL = "email"
    MCP = "mcp"
    ACP = "acp"


class ConflictStatus(str, Enum):
    DETECTED = "detected"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class AgentStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Visibility(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    CONFIDENTIAL = "confidential"


class DigestType(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


# =====================================================
# BASE MODELS
# =====================================================

class Participant(BaseModel):
    """Event participant model."""
    model_config = ConfigDict(from_attributes=True)
    
    name: str
    email: Optional[str] = None
    agent_id: Optional[str] = None
    role: str = "attendee"  # organizer, attendee, optional, resource
    status: str = "pending"  # pending, accepted, declined, tentative


class Reminder(BaseModel):
    """Event reminder model."""
    model_config = ConfigDict(from_attributes=True)
    
    type: NotificationType = NotificationType.EMAIL
    minutes_before: int = 15
    sent: bool = False
    sent_at: Optional[datetime] = None


class EventBase(BaseModel):
    """Base event model."""
    model_config = ConfigDict(from_attributes=True)
    
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    event_type: EventType = EventType.MEETING
    start_time: datetime
    end_time: datetime
    timezone: str = "UTC"
    location: Optional[str] = None
    virtual_link: Optional[str] = None
    participants: List[Participant] = Field(default_factory=list)
    reminders: List[Reminder] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    priority: Priority = Priority.MEDIUM
    visibility: Visibility = Visibility.PRIVATE
    
    @validator('end_time')
    def end_time_must_be_after_start(cls, v, values):
        if 'start_time' in values and v <= values['start_time']:
            raise ValueError('end_time must be after start_time')
        return v


# =====================================================
# REQUEST/RESPONSE MODELS
# =====================================================

class EventCreate(EventBase):
    """Request model for creating an event."""
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "title": "Demo with ClientX",
            "description": "Product walkthrough meeting",
            "event_type": "demo",
            "start_time": "2026-05-05T10:00:00Z",
            "end_time": "2026-05-05T11:00:00Z",
            "timezone": "UTC",
            "location": "Zoom Room A",
            "participants": [
                {"name": "John Doe", "email": "john@example.com", "role": "organizer"},
                {"name": "ClientX Rep", "email": "client@example.com"}
            ],
            "priority": "high"
        }
    })
    
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None  # RRULE format
    source: SourceChannel = SourceChannel.API
    external_id: Optional[str] = None


class EventUpdate(BaseModel):
    """Request model for updating an event."""
    model_config = ConfigDict(from_attributes=True)
    
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    event_type: Optional[EventType] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    timezone: Optional[str] = None
    location: Optional[str] = None
    virtual_link: Optional[str] = None
    participants: Optional[List[Participant]] = None
    reminders: Optional[List[Reminder]] = None
    tags: Optional[List[str]] = None
    priority: Optional[Priority] = None
    visibility: Optional[Visibility] = None
    status: Optional[EventStatus] = None


class EventResponse(EventBase):
    """Response model for event operations."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    is_recurring: bool
    recurrence_id: Optional[UUID] = None
    source: SourceChannel
    external_id: Optional[str] = None
    status: EventStatus
    organizer_id: Optional[str] = None
    organizer_email: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class EventListResponse(BaseModel):
    """Response model for listing events."""
    model_config = ConfigDict(from_attributes=True)
    
    events: List[EventResponse]
    total: int
    page: int = 1
    page_size: int = 50


class ListEventsFilter(BaseModel):
    """Filter model for listing events."""
    model_config = ConfigDict(from_attributes=True)
    
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    date: Optional[str] = None  # ISO date string YYYY-MM-DD
    event_type: Optional[EventType] = None
    status: Optional[EventStatus] = None
    organizer_id: Optional[str] = None
    participant_email: Optional[str] = None
    tags: Optional[List[str]] = None
    search: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=100)


# =====================================================
# RECURRING EVENT MODELS
# =====================================================

class RecurringEventCreate(BaseModel):
    """Request model for creating recurring events."""
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "title": "Weekly Ops Sync",
            "description": "Weekly operations review",
            "interval": "weekly",
            "start_date": "2026-05-05T10:00:00Z",
            "duration_minutes": 60,
            "recurrence_count": 10
        }
    })
    
    title: str
    description: Optional[str] = None
    event_type: EventType = EventType.MEETING
    interval: RecurrenceInterval
    start_date: datetime
    duration_minutes: int = Field(60, ge=15, le=1440)
    recurrence_count: Optional[int] = Field(10, ge=1, le=52)
    end_date: Optional[datetime] = None
    timezone: str = "UTC"
    location: Optional[str] = None
    participants: List[Participant] = Field(default_factory=list)
    priority: Priority = Priority.MEDIUM


# =====================================================
# CONFLICT MODELS
# =====================================================

class Conflict(BaseModel):
    """Conflict model."""
    model_config = ConfigDict(from_attributes=True)
    
    event: str
    conflict: str
    event_id: UUID
    conflicting_event_id: UUID
    overlap_start: datetime
    overlap_end: datetime
    suggested_time: Optional[datetime] = None
    suggested_end_time: Optional[datetime] = None
    reason: Optional[str] = None


class ConflictResponse(BaseModel):
    """Response model for conflict detection."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    event_id: UUID
    conflicting_event_id: UUID
    conflict_type: str
    overlap_start: datetime
    overlap_end: datetime
    suggested_start: Optional[datetime] = None
    suggested_end: Optional[datetime] = None
    suggested_reason: Optional[str] = None
    status: ConflictStatus
    created_at: datetime


class ConflictResolutionRequest(BaseModel):
    """Request model for resolving conflicts."""
    model_config = ConfigDict(from_attributes=True)
    
    conflict_id: UUID
    resolution_action: str  # reschedule_event, reschedule_conflicting, merge, cancel
    new_start_time: Optional[datetime] = None
    new_end_time: Optional[datetime] = None
    reason: Optional[str] = None


class ConflictResolutionResponse(BaseModel):
    """Response model for conflict resolution."""
    model_config = ConfigDict(from_attributes=True)
    
    resolved: bool
    conflicts_remaining: int
    action_taken: str
    affected_events: List[UUID]
    message: str


# =====================================================
# AGENT MODELS
# =====================================================

class Agent(BaseModel):
    """Agent model."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    agent_id: str
    name: str
    agent_type: str
    description: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)
    status: AgentStatus
    webhook_url: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class AgentAvailability(BaseModel):
    """Agent availability slot."""
    model_config = ConfigDict(from_attributes=True)
    
    day_of_week: int = Field(0, ge=0, le=6)
    start_time: time
    end_time: time


class AvailabilityRequest(BaseModel):
    """Request to check agent availability."""
    model_config = ConfigDict(from_attributes=True)
    
    agent_ids: List[str]
    start_time: datetime
    end_time: datetime
    duration_minutes: Optional[int] = None


class AvailabilityResponse(BaseModel):
    """Response for agent availability check."""
    model_config = ConfigDict(from_attributes=True)
    
    agent_id: str
    name: str
    available: bool
    conflicts: Optional[List[Conflict]] = None
    next_available: Optional[datetime] = None


# =====================================================
# DIGEST MODELS
# =====================================================

class DigestRequest(BaseModel):
    """Request model for generating a digest."""
    model_config = ConfigDict(from_attributes=True)
    
    digest_type: DigestType = DigestType.DAILY
    user_id: Optional[str] = None
    team_id: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class DigestResponse(BaseModel):
    """Response model for digest generation."""
    model_config = ConfigDict(from_attributes=True)
    
    events_scheduled: int
    conflicts_detected: List[Conflict]
    renewals_due: int
    actions: List[str]
    period_start: datetime
    period_end: datetime
    generated_at: datetime
    
    def to_slack_format(self) -> str:
        """Format digest for Slack message."""
        lines = [
            "*AgentCalendarBox Digest*",
            f"",
            f"`*Events Scheduled:* {self.events_scheduled}`,
            f"`*Conflicts Detected:* {len(self.conflicts_detected)}`,
            f"`*Renewals Due:* {self.renewals_due}`,
            f"",
            f"*Actions Taken:*"
        ]
        for action in self.actions:
            lines.append(f"• {action}")
        
        if self.conflicts_detected:
            lines.append(f"")
            lines.append(f"*Conflict Details:*")
            for c in self.conflicts_detected:
                lines.append(f"• `{c.event}` conflicts with `{c.conflict}`")
                if c.suggested_time:
                    lines.append(f"  Suggested: `{c.suggested_time.isoformat()}`")
        
        return "\n".join(lines)


# =====================================================
# NOTIFICATION MODELS
# =====================================================

class NotificationRequest(BaseModel):
    """Request model for sending notifications."""
    model_config = ConfigDict(from_attributes=True)
    
    event_id: Optional[UUID] = None
    notification_type: NotificationType
    recipient_address: str
    subject: str
    body: str
    scheduled_at: Optional[datetime] = None


class NotificationResponse(BaseModel):
    """Response model for notification operations."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    status: str
    sent_at: Optional[datetime] = None
    error_message: Optional[str] = None


# =====================================================
# MCP/ACP MODELS
# =====================================================

class MCPRequest(BaseModel):
    """Multi-Channel Processing request."""
    model_config = ConfigDict(from_attributes=True)
    
    channel: str
    channel_id: str
    raw_payload: Dict[str, Any]
    source: SourceChannel


class MCPResponse(BaseModel):
    """MCP processing response."""
    model_config = ConfigDict(from_attributes=True)
    
    request_id: UUID
    status: str
    parsed_intent: str
    extracted_data: Dict[str, Any]
    confidence_score: float
    event_id: Optional[UUID] = None
    response_message: str


class ACPWorkflowRequest(BaseModel):
    """Agent Control Protocol workflow request."""
    model_config = ConfigDict(from_attributes=True)
    
    workflow_type: str
    initiator_agent_id: str
    target_event_id: Optional[UUID] = None
    context: Dict[str, Any] = Field(default_factory=dict)


class ACPWorkflowResponse(BaseModel):
    """ACP workflow response."""
    model_config = ConfigDict(from_attributes=True)
    
    workflow_id: UUID
    status: str
    current_step: int
    total_steps: int
    result: Optional[Dict[str, Any]] = None
    trace_id: Optional[str] = None


# =====================================================
# ERROR MODELS
# =====================================================

class ErrorResponse(BaseModel):
    """Standard error response."""
    model_config = ConfigDict(from_attributes=True)
    
    error: str
    message: str
    code: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class ValidationError(BaseModel):
    """Validation error detail."""
    model_config = ConfigDict(from_attributes=True)
    
    field: str
    message: str
    value: Optional[Any] = None
