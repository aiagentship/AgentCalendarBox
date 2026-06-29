"""
AgentCalendarBox - Event Service
================================
Core event management operations.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import and_, or_, select, func, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    EventCreate, EventUpdate, EventResponse, EventListResponse,
    ListEventsFilter, RecurringEventCreate, Participant, Reminder,
    SourceChannel, EventStatus, Priority
)
from app.database import DatabaseContext


class EventService:
    """Service for event CRUD operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_event(
        self,
        event_data: EventCreate,
        actor_id: Optional[str] = None,
        source: SourceChannel = SourceChannel.API
    ) -> EventResponse:
        """Create a new event."""
        from app.database import set_actor_context
        await set_actor_context(self.session, actor_id or "system", "system", source.value)
        
        # Convert pydantic model to dict
        event_dict = event_data.model_dump(exclude={'is_recurring', 'recurrence_rule'})
        
        # Serialize complex fields
        event_dict['participants'] = [
            p.model_dump() for p in event_data.participants
        ] if event_data.participants else []
        
        event_dict['reminders'] = [
            r.model_dump() for r in event_data.reminders
        ] if event_data.reminders else [
            {'type': 'email', 'minutes_before': 15, 'sent': False}
        ]
        
        # Build insert query
        query = """
            INSERT INTO events (
                title, description, event_type, start_time, end_time, timezone,
                location, virtual_link, participants, reminders, tags, priority,
                visibility, status, is_recurring, recurrence_rule, source,
                external_id, created_by, updated_by
            ) VALUES (
                :title, :description, :event_type, :start_time, :end_time, :timezone,
                :location, :virtual_link, :participants::jsonb, :reminders::jsonb,
                :tags, :priority, :visibility, 'scheduled', :is_recurring,
                :recurrence_rule, :source, :external_id, :created_by, :created_by
            ) RETURNING *
        """
        
        params = {
            **event_dict,
            'is_recurring': event_data.is_recurring,
            'recurrence_rule': event_data.recurrence_rule,
            'source': source.value,
            'created_by': actor_id,
            'tags': event_data.tags if event_data.tags else []
        }
        
        result = await self.session.execute(query, params)
        row = result.fetchone()
        
        await self.session.commit()
        
        return EventResponse(**self._row_to_dict(row))
    
    async def get_event(self, event_id: UUID) -> Optional[EventResponse]:
        """Get event by ID."""
        query = select("*").select_from("events").where("id = :event_id")
        result = await self.session.execute(query, {"event_id": event_id})
        row = result.fetchone()
        
        if not row:
            return None
        
        return EventResponse(**self._row_to_dict(row))
    
    async def update_event(
        self,
        event_id: UUID,
        event_data: EventUpdate,
        actor_id: Optional[str] = None,
        source: SourceChannel = SourceChannel.API
    ) -> Optional[EventResponse]:
        """Update an existing event."""
        from app.database import set_actor_context
        await set_actor_context(self.session, actor_id or "system", "system", source.value)
        
        # Check if event exists
        existing = await self.get_event(event_id)
        if not existing:
            return None
        
        # Build update fields dynamically
        update_fields = []
        params = {"event_id": event_id, "updated_by": actor_id}
        
        update_dict = event_data.model_dump(exclude_unset=True)
        
        for key, value in update_dict.items():
            if key in ['participants', 'reminders', 'tags']:
                update_fields.append(f"{key} = :{key}::jsonb")
                params[key] = [v.model_dump() for v in value] if value else []
            else:
                update_fields.append(f"{key} = :{key}")
                params[key] = value
        
        update_fields.append("updated_by = :updated_by")
        
        query = f"""
            UPDATE events 
            SET {', '.join(update_fields)}
            WHERE id = :event_id
            RETURNING *
        """
        
        result = await self.session.execute(query, params)
        row = result.fetchone()
        
        await self.session.commit()
        
        return EventResponse(**self._row_to_dict(row))
    
    async def delete_event(
        self,
        event_id: UUID,
        actor_id: Optional[str] = None,
        source: SourceChannel = SourceChannel.API
    ) -> bool:
        """Delete an event (soft delete - mark as cancelled)."""
        from app.database import set_actor_context
        await set_actor_context(self.session, actor_id or "system", "system", source.value)
        
        query = """
            UPDATE events 
            SET status = 'cancelled', updated_by = :actor_id
            WHERE id = :event_id
            RETURNING id
        """
        
        result = await self.session.execute(
            query,
            {"event_id": event_id, "actor_id": actor_id}
        )
        await self.session.commit()
        
        return result.fetchone() is not None
    
    async def list_events(
        self,
        filters: ListEventsFilter,
        actor_id: Optional[str] = None
    ) -> EventListResponse:
        """List events with filters."""
        # Build WHERE conditions
        conditions = []
        params = {}
        
        if filters.date:
            # Parse date and create time range
            date = datetime.fromisoformat(filters.date)
            start = date.replace(hour=0, minute=0, second=0)
            end = date.replace(hour=23, minute=59, second=59)
            conditions.append("start_time >= :start_date")
            conditions.append("start_time <= :end_date")
            params['start_date'] = start
            params['end_date'] = end
        elif filters.start_date and filters.end_date:
            conditions.append("(start_time <= :end_date AND end_time >= :start_date)")
            params['start_date'] = filters.start_date
            params['end_date'] = filters.end_date
        
        if filters.event_type:
            conditions.append("event_type = :event_type")
            params['event_type'] = filters.event_type.value
        
        if filters.status:
            conditions.append("status = :status")
            params['status'] = filters.status.value
        else:
            conditions.append("status != 'cancelled'")
        
        if filters.organizer_id:
            conditions.append("organizer_id = :organizer_id")
            params['organizer_id'] = filters.organizer_id
        
        if filters.participant_email:
            conditions.append("participants::text LIKE :participant_email")
            params['participant_email'] = f'%{filters.participant_email}%'
        
        if filters.tags:
            conditions.append("tags && :tags")
            params['tags'] = filters.tags
        
        if filters.search:
            conditions.append(
                "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, '')) @@ plainto_tsquery('english', :search)"
            )
            params['search'] = filters.search
        
        where_clause = " AND ".join(conditions) if conditions else "TRUE"
        
        # Count query
        count_query = f"SELECT COUNT(*) FROM events WHERE {where_clause}"
        count_result = await self.session.execute(count_query, params)
        total = count_result.scalar()
        
        # Main query with pagination
        offset = (filters.page - 1) * filters.page_size
        query = f"""
            SELECT * FROM events 
            WHERE {where_clause}
            ORDER BY start_time ASC
            LIMIT :limit OFFSET :offset
        """
        params['limit'] = filters.page_size
        params['offset'] = offset
        
        result = await self.session.execute(query, params)
        rows = result.fetchall()
        
        events = [EventResponse(**self._row_to_dict(row)) for row in rows]
        
        return EventListResponse(
            events=events,
            total=total,
            page=filters.page,
            page_size=filters.page_size
        )
    
    async def create_recurring_events(
        self,
        event_data: RecurringEventCreate,
        actor_id: Optional[str] = None,
        source: SourceChannel = SourceChannel.API
    ) -> List[EventResponse]:
        """Create a series of recurring events."""
        from croniter import croniter
        
        events = []
        
        # Generate start times based on interval
        start_times = []
        current = event_data.start_date
        
        if event_data.end_date:
            while current <= event_data.end_date:
                start_times.append(current)
                current = self._add_interval(current, event_data.interval)
        elif event_data.recurrence_count:
            for _ in range(event_data.recurrence_count):
                start_times.append(current)
                current = self._add_interval(current, event_data.interval)
        
        # Create events
        for start_time in start_times:
            end_time = start_time + timedelta(minutes=event_data.duration_minutes)
            
            event = EventCreate(
                title=event_data.title,
                description=event_data.description,
                event_type=event_data.event_type,
                start_time=start_time,
                end_time=end_time,
                timezone=event_data.timezone,
                location=event_data.location,
                participants=event_data.participants,
                priority=event_data.priority,
                is_recurring=True,
                source=source
            )
            
            created = await self.create_event(event, actor_id, source)
            events.append(created)
        
        return events
    
    def _add_interval(self, dt: datetime, interval: str) -> datetime:
        """Add an interval to a datetime."""
        if interval == "daily":
            return dt + timedelta(days=1)
        elif interval == "weekly":
            return dt + timedelta(weeks=1)
        elif interval == "biweekly":
            return dt + timedelta(weeks=2)
        elif interval == "monthly":
            # Approximate month handling
            if dt.month == 12:
                return dt.replace(year=dt.year + 1, month=1)
            else:
                return dt.replace(month=dt.month + 1)
        elif interval == "yearly":
            return dt.replace(year=dt.year + 1)
        return dt
    
    def _row_to_dict(self, row) -> Dict[str, Any]:
        """Convert database row to dictionary."""
        result = {}
        for key in row.keys():
            value = getattr(row, key)
            # Handle datetime fields
            if isinstance(value, datetime):
                result[key] = value
            else:
                result[key] = value
        return result


# Service factory
async def get_event_service(session: AsyncSession) -> EventService:
    """Create event service instance."""
    return EventService(session)
