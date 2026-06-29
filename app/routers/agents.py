"""
AgentCalendarBox - Agent Routes
=================================
FastAPI routes for agent management.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    Agent, AvailabilityRequest, AvailabilityResponse,
    AgentStatus, ErrorResponse
)
from app.services.agent_service import AgentService, get_agent_service

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get(
    "/",
    response_model=List[Agent]
)
async def list_agents(
    agent_type: Optional[str] = Query(None, description="Filter by agent type"),
    status: Optional[AgentStatus] = Query(None, description="Filter by status"),
    db: AsyncSession = Depends(get_db)
):
    """List all registered agents."""
    service = AgentService(db)
    return await service.list_agents(agent_type, status)


@router.get(
    "/{agent_id}",
    response_model=Agent,
    responses={
        404: {"model": ErrorResponse, "description": "Agent not found"}
    }
)
async def get_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get agent by ID."""
    service = AgentService(db)
    agent = await service.get_agent(agent_id)
    
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent {agent_id} not found"
        )
    
    return agent


@router.post(
    "/availability",
    response_model=List[AvailabilityResponse]
)
async def check_availability(
    request: AvailabilityRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Check agent availability for a time range.
    
    Returns availability status for each agent.
    """
    service = AgentService(db)
    return await service.check_availability(request)


@router.get(
    "/{agent_id}/bookings",
    response_model=List[dict]
)
async def get_agent_bookings(
    agent_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get all bookings for an agent."""
    result = await db.execute("""
        SELECT e.*, ab.booking_type
        FROM events e
        JOIN agent_bookings ab ON e.id = ab.event_id
        JOIN agents a ON ab.agent_id = a.id
        WHERE a.agent_id = :agent_id
          AND e.status = 'scheduled'
        ORDER BY e.start_time ASC
    """, {"agent_id": agent_id})
    
    rows = result.fetchall()
    return [{"id": r.id, "title": r.title, "start_time": r.start_time} for r in rows]


@router.post(
    "/{agent_id}/ping",
    status_code=status.HTTP_204_NO_CONTENT
)
async def ping_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Update agent last seen timestamp."""
    from datetime import datetime
    
    service = AgentService(db)
    success = await service.update_agent_status(
        agent_id,
        AgentStatus.ACTIVE,
        last_seen=datetime.utcnow()
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent {agent_id} not found"
        )
    
    return None
