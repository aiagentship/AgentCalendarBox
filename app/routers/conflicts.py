"""
AgentCalendarBox - Conflict Routes
==================================
FastAPI routes for conflict resolution.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    ConflictResponse, ConflictResolutionRequest, ConflictResolutionResponse,
    ErrorResponse, ConflictStatus
)
from app.services.conflict_service import ConflictService, get_conflict_service

router = APIRouter(prefix="/conflicts", tags=["conflicts"])


@router.get(
    "/",
    response_model=List[ConflictResponse]
)
async def list_conflicts(
    status: Optional[ConflictStatus] = Query(None, description="Filter by status"),
    event_id: Optional[UUID] = Query(None, description="Filter by event ID"),
    db: AsyncSession = Depends(get_db)
):
    """
    List scheduling conflicts.
    
    - **status**: detected, acknowledged, resolved, ignored
    """
    service = ConflictService(db)
    return await service.get_conflicts(status=status, event_id=event_id)


@router.get(
    "/{conflict_id}",
    response_model=ConflictResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Conflict not found"}
    }
)
async def get_conflict(
    conflict_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get conflict by ID."""
    service = ConflictService(db)
    conflicts = await service.get_conflicts()
    
    for conflict in conflicts:
        if conflict.id == conflict_id:
            return conflict
    
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Conflict {conflict_id} not found"
    )


@router.post(
    "/resolve",
    response_model=ConflictResolutionResponse
)
async def resolve_conflict(
    request: ConflictResolutionRequest,
    actor_id: Optional[str] = Query(None, description="ID of the actor resolving the conflict"),
    db: AsyncSession = Depends(get_db)
):
    """
    Resolve a scheduling conflict.
    
    Actions: reschedule_event, reschedule_conflicting, merge, cancel
    """
    service = ConflictService(db)
    
    try:
        result = await service.resolve_conflict(request, actor_id)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post(
    "/detect",
    response_model=List[dict]
)
async def detect_conflicts(
    start_time: Optional[str] = Query(None, description="Start time for conflict detection"),
    end_time: Optional[str] = Query(None, description="End time for conflict detection"),
    db: AsyncSession = Depends(get_db)
):
    """
    Detect conflicts in a time range.
    
    Returns list of detected conflicts.
    """
    from datetime import datetime
    
    service = ConflictService(db)
    
    if start_time and end_time:
        try:
            start = datetime.fromisoformat(start_time)
            end = datetime.fromisoformat(end_time)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid datetime format. Use ISO 8601 format."
            )
    else:
        # Default to next 24 hours
        from datetime import timedelta
        now = datetime.utcnow()
        start = now
        end = now + timedelta(days=1)
    
    conflicts = await service.detect_conflicts(
        start_time=start,
        end_time=end
    )
    
    return [c.model_dump() for c in conflicts]
