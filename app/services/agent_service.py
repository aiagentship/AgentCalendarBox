"""
AgentCalendarBox - Agent Service
================================
Manage autonomous agents and their operations.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Agent, AgentAvailability, AvailabilityRequest, AvailabilityResponse,
    AgentStatus, Participant
)


class AgentService:
    """Service for agent management."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_agent(self, agent_id: str) -> Optional[Agent]:
        """Get agent by ID."""
        result = await self.session.execute(
            "SELECT * FROM agents WHERE agent_id = :agent_id",
            {"agent_id": agent_id}
        )
        row = result.fetchone()
        if row:
            return Agent(**self._row_to_dict(row))
        return None
    
    async def get_agent_by_uuid(self, agent_uuid: UUID) -> Optional[Agent]:
        """Get agent by UUID."""
        result = await self.session.execute(
            "SELECT * FROM agents WHERE id = :id",
            {"id": agent_uuid}
        )
        row = result.fetchone()
        if row:
            return Agent(**self._row_to_dict(row))
        return None
    
    async def list_agents(
        self,
        agent_type: Optional[str] = None,
        status: Optional[AgentStatus] = None
    ) -> List[Agent]:
        """List all agents."""
        query = "SELECT * FROM agents WHERE TRUE"
        params = {}
        
        if agent_type:
            query += " AND agent_type = :agent_type"
            params["agent_type"] = agent_type
        
        if status:
            query += " AND status = :status"
            params["status"] = status.value
        
        query += " ORDER BY name"
        
        result = await self.session.execute(query, params)
        rows = result.fetchall()
        
        return [Agent(**self._row_to_dict(row)) for row in rows]
    
    async def check_availability(
        self,
        request: AvailabilityRequest
    ) -> List[AvailabilityResponse]:
        """Check agent availability for a time range."""
        responses = []
        
        for agent_id in request.agent_ids:
            agent = await self.get_agent(agent_id)
            if not agent:
                continue
            
            # Check if agent is available
            query = """
                SELECT e.title, e.start_time, e.end_time
                FROM events e
                JOIN agent_bookings ab ON e.id = ab.event_id
                JOIN agents a ON ab.agent_id = a.id
                WHERE a.agent_id = :agent_id
                  AND e.status = 'scheduled'
                  AND e.start_time < :end_time
                  AND e.end_time > :start_time
            """
            
            result = await self.session.execute(query, {
                "agent_id": agent_id,
                "start_time": request.start_time,
                "end_time": request.end_time
            })
            
            conflicts = result.fetchall()
            
            # Find next available slot
            next_available = None
            if conflicts:
                # Find first gap after conflicts
                last_conflict_end = max(c.end_time for c in conflicts)
                next_available = last_conflict_end + timedelta(minutes=15)
            
            responses.append(AvailabilityResponse(
                agent_id=agent_id,
                name=agent.name,
                available=len(conflicts) == 0,
                conflicts=[
                    {"event": c.title, "overlap_start": c.start_time, "overlap_end": c.end_time}
                    for c in conflicts
                ] if conflicts else None,
                next_available=next_available
            ))
        
        return responses
    
    async def book_agent(
        self,
        agent_id: str,
        event_id: UUID,
        booking_type: str = "assigned"
    ) -> bool:
        """Book an agent for an event."""
        # Get agent UUID
        agent = await self.get_agent(agent_id)
        if not agent:
            return False
        
        # Insert booking
        try:
            await self.session.execute("""
                INSERT INTO agent_bookings (agent_id, event_id, booking_type)
                VALUES (
                    (SELECT id FROM agents WHERE agent_id = :agent_id),
                    :event_id, :booking_type
                )
            """, {
                "agent_id": agent_id,
                "event_id": event_id,
                "booking_type": booking_type
            })
            await self.session.commit()
            return True
        except Exception:
            return False
    
    async def unbook_agent(
        self,
        agent_id: str,
        event_id: UUID
    ) -> bool:
        """Remove agent booking."""
        result = await self.session.execute("""
            DELETE FROM agent_bookings
            WHERE agent_id = (SELECT id FROM agents WHERE agent_id = :agent_id)
              AND event_id = :event_id
            RETURNING id
        """, {
            "agent_id": agent_id,
            "event_id": event_id
        })
        await self.session.commit()
        return result.fetchone() is not None
    
    async def update_agent_status(
        self,
        agent_id: str,
        status: AgentStatus,
        last_seen: Optional[datetime] = None
    ) -> bool:
        """Update agent status."""
        updates = ["status = :status"]
        params = {"agent_id": agent_id, "status": status.value}
        
        if last_seen:
            updates.append("last_seen_at = :last_seen")
            params["last_seen"] = last_seen
        
        query = f"""
            UPDATE agents 
            SET {', '.join(updates)}
            WHERE agent_id = :agent_id
            RETURNING id
        """
        
        result = await self.session.execute(query, params)
        await self.session.commit()
        return result.fetchone() is not None
    
    async def create_agent(
        self,
        agent_data: Dict[str, Any]
    ) -> Agent:
        """Create a new agent."""
        result = await self.session.execute("""
            INSERT INTO agents (agent_id, name, agent_type, description, permissions, config)
            VALUES (:agent_id, :name, :agent_type, :description, :permissions::jsonb, :config::jsonb)
            RETURNING *
        """, {
            "agent_id": agent_data["agent_id"],
            "name": agent_data["name"],
            "agent_type": agent_data.get("agent_type", "other"),
            "description": agent_data.get("description"),
            "permissions": agent_data.get("permissions", []),
            "config": agent_data.get("config", {})
        })
        await self.session.commit()
        row = result.fetchone()
        return Agent(**self._row_to_dict(row))
    
    def _row_to_dict(self, row) -> Dict[str, Any]:
        """Convert database row to dictionary."""
        return {key: getattr(row, key) for key in row.keys()}


async def get_agent_service(session: AsyncSession) -> AgentService:
    """Create agent service instance."""
    return AgentService(session)
