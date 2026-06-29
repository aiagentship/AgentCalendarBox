"""
AgentCalendarBox - Audit Routes
================================
FastAPI routes for audit log access.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/")
async def get_audit_logs(
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    actor_id: Optional[str] = Query(None, description="Filter by actor"),
    action: Optional[str] = Query(None, description="Filter by action"),
    start_date: Optional[str] = Query(None, description="Start date filter"),
    end_date: Optional[str] = Query(None, description="End date filter"),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """
    Get audit logs with optional filters.
    """
    query = "SELECT * FROM audit_log WHERE TRUE"
    params = {}
    
    if entity_type:
        query += " AND entity_type = :entity_type"
        params["entity_type"] = entity_type
    
    if entity_id:
        query += " AND entity_id = :entity_id"
        params["entity_id"] = entity_id
    
    if actor_id:
        query += " AND actor_id = :actor_id"
        params["actor_id"] = actor_id
    
    if action:
        query += " AND action = :action"
        params["action"] = action
    
    if start_date:
        query += " AND created_at >= :start_date"
        params["start_date"] = datetime.fromisoformat(start_date)
    
    if end_date:
        query += " AND created_at <= :end_date"
        params["end_date"] = datetime.fromisoformat(end_date)
    
    query += " ORDER BY created_at DESC LIMIT :limit"
    params["limit"] = limit
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [
        {
            "id": r.id,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "actor_type": r.actor_type,
            "actor_id": r.actor_id,
            "source": r.source,
            "created_at": r.created_at,
            "compliance_check": r.compliance_check
        }
        for r in rows
    ]


@router.get("/entity/{entity_type}/{entity_id}")
async def get_entity_history(
    entity_type: str,
    entity_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get complete audit history for an entity."""
    result = await db.execute("""
        SELECT * FROM audit_log
        WHERE entity_type = :entity_type AND entity_id = :entity_id
        ORDER BY created_at ASC
    """, {"entity_type": entity_type, "entity_id": entity_id})
    
    rows = result.fetchall()
    
    return [
        {
            "id": r.id,
            "action": r.action,
            "actor": {"type": r.actor_type, "id": r.actor_id},
            "source": r.source,
            "timestamp": r.created_at,
            "changes": {
                "previous": r.previous_state,
                "new": r.new_state
            } if r.previous_state or r.new_state else None,
            "compliance": r.compliance_check
        }
        for r in rows
    ]
