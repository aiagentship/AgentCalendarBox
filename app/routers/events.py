"""
AgentCalendarBox - Event Routes
===============================
FastAPI routes for event management.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    EventCreate, EventUpdate, EventResponse, EventListResponse,
    ListEventsFilter, RecurringEventCreate, Conflict,
    ErrorResponse
)
from app.services.event_service import EventService, get_event_service
from app.services.conflict_service import ConflictService, get_conflict_service

router = APIRouter(prefix="/events", tags=["events"])


@router.post(
    "/create",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Bad request"},
        422: {"model": ErrorResponse, "description": "Validation error"}
    }
)
async def create_event(
    event: EventCreate,
    actor_id: Optional[str] = Query(None, description="ID of the actor creating the event"),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new calendar event.
    
    - **title**: Event title (required)
    - **start_time**: Start time in ISO 8601 format (required)
    - **end_time**: End time in ISO 8601 format (required)
    - **participants**: List of attendees
    """
    service = EventService(db)
    try:
        return await service.create_event(event, actor_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Event not found"}
    }
)
async def get_event(
    event_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get event by ID."""
    service = EventService(db)
    event = await service.get_event(event_id)
    
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found"
        )
    
    return event


@router.patch(
    "/{event_id}",
    response_model=EventResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Event not found"}
    }
)
async def update_event(
    event_id: UUID,
    event_update: EventUpdate,
    actor_id: Optional[str] = Query(None, description="ID of the actor updating the event"),
    db: AsyncSession = Depends(get_db)
):
    """Update an existing event."""
    service = EventService(db)
    
    updated = await service.update_event(event_id, event_update, actor_id)
    
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found"
        )
    
    return updated


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"model": ErrorResponse, "description": "Event not found"}
    }
)
async def delete_event(
    event_id: UUID,
    actor_id: Optional[str] = Query(None, description="ID of the actor deleting the event"),
    db: AsyncSession = Depends(get_db)
):
    """Delete (cancel) an event."""
    service = EventService(db)
    success = await service.delete_event(event_id, actor_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found"
        )
    
    return None


@router.get(
    "/",
    response_model=EventListResponse
)
async def list_events(
    date: Optional[str] = Query(None, description="Filter by date (YYYY-MM-DD)"),
    start_date: Optional[str] = Query(None, description="Filter by start date range"),
    end_date: Optional[str] = Query(None, description="Filter by end date range"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    status: Optional[str] = Query(None, description="Filter by status"),
    organizer_id: Optional[str] = Query(None, description="Filter by organizer"),
    search: Optional[str] = Query(None, description="Search in title/description"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db)
):
    """
    List events with optional filters.
    
    Returns paginated list of events.
    """
    from datetime import datetime
    
    filters = ListEventsFilter(
        date=date,
        start_date=datetime.fromisoformat(start_date) if start_date else None,
        end_date=datetime.fromisoformat(end_date) if end_date else None,
        event_type=event_type,
        status=status,
        organizer_id=organizer_id,
        search=search,
        page=page,
        page_size=page_size
    )
    
    service = EventService(db)
    return await service.list_events(filters)


@router.post(
    "/recurring",
    response_model=List[EventResponse],
    status_code=status.HTTP_201_CREATED
)
async def create_recurring_events(
    recurring_event: RecurringEventCreate,
    actor_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a series of recurring events.
    
    - **interval**: daily, weekly, biweekly, monthly, yearly
    - **recurrence_count**: Number of occurrences (1-52)
    """
    service = EventService(db)
    return await service.create_recurring_events(recurring_event, actor_id)


# =====================================================
# CONFLICT ENDPOINTS
# =====================================================

@router.get(
    "/{event_id}/conflicts",
    response_model=List[Conflict]
)
async def get_event_conflicts(
    event_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get conflicts for a specific event."""
    service = ConflictService(db)
    conflicts = await service.detect_conflicts(event_id=event_id)
    return conflicts
