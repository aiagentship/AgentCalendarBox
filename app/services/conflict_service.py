"""
AgentCalendarBox - Conflict Resolution Service
============================================
Detect and resolve scheduling conflicts.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Conflict, ConflictResponse, ConflictResolutionRequest,
    ConflictResolutionResponse, ConflictStatus, EventResponse
)


class ConflictService:
    """Service for conflict detection and resolution."""
    
    def __init__(self, session: AsyncSession, event_service=None):
        self.session = session
        self.event_service = event_service
    
    async def detect_conflicts(
        self,
        event_id: Optional[UUID] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        participants: Optional[List[str]] = None
    ) -> List[Conflict]:
        """Detect conflicts for an event or time range."""
        conflicts = []
        
        if event_id:
            # Get event details
            query = "SELECT * FROM events WHERE id = :event_id AND status = 'scheduled'"
            result = await self.session.execute(query, {"event_id": event_id})
            event = result.fetchone()
            
            if not event:
                return []
            
            start_time = event.start_time
            end_time = event.end_time
            
            # Get participants
            participants = [
                p.get('email') for p in event.participants or []
                if p.get('email')
            ]
        
        if not start_time or not end_time:
            return []
        
        # Find overlapping events
        query = """
            SELECT e.* FROM events e
            WHERE e.status = 'scheduled'
              AND e.id != COALESCE(:event_id, e.id)
              AND e.start_time < :end_time
              AND e.end_time > :start_time
        """
        
        params = {
            "event_id": event_id,
            "start_time": start_time,
            "end_time": end_time
        }
        
        # Add participant filter if provided
        if participants:
            query += " AND EXISTS ("
            query += " SELECT 1 FROM jsonb_array_elements(e.participants) p "
            query += " WHERE p->>'email' = ANY(:participants)"
            query += ")"
            params["participants"] = participants
        
        result = await self.session.execute(query, params)
        overlapping = result.fetchall()
        
        for overlap in overlapping:
            # Calculate overlap
            overlap_start = max(start_time, overlap.start_time)
            overlap_end = min(end_time, overlap.end_time)
            
            # Get the current event title
            current_title = "Event"
            if event_id:
                current_result = await self.session.execute(
                    "SELECT title FROM events WHERE id = :event_id",
                    {"event_id": event_id}
                )
                current_row = current_result.fetchone()
                if current_row:
                    current_title = current_row.title
            
            # Suggest alternative time
            suggested_time = await self._suggest_alternative_time(
                start_time, end_time, overlap.start_time, overlap.end_time,
                duration=(end_time - start_time).total_seconds() / 60
            )
            
            conflicts.append(Conflict(
                event=current_title,
                conflict=overlap.title,
                event_id=event_id or UUID(int=0),
                conflicting_event_id=overlap.id,
                overlap_start=overlap_start,
                overlap_end=overlap_end,
                suggested_time=suggested_time[0] if suggested_time else None,
                suggested_end_time=suggested_time[1] if suggested_time else None,
                reason="Overlapping schedule"
            ))
        
        return conflicts
    
    async def resolve_conflict(
        self,
        request: ConflictResolutionRequest,
        actor_id: Optional[str] = None
    ) -> ConflictResolutionResponse:
        """Resolve a scheduling conflict."""
        action = request.resolution_action
        affected_events = []
        
        # Get conflict details
        query = "SELECT * FROM conflicts WHERE id = :conflict_id"
        result = await self.session.execute(
            query,
            {"conflict_id": request.conflict_id}
        )
        conflict_row = result.fetchone()
        
        if not conflict_row:
            return ConflictResolutionResponse(
                resolved=False,
                conflicts_remaining=0,
                action_taken="none",
                affected_events=[],
                message="Conflict not found"
            )
        
        event_id = conflict_row.event_id
        conflicting_event_id = conflict_row.conflicting_event_id
        
        if action == "reschedule_event":
            # Reschedule the primary event
            if request.new_start_time and request.new_end_time:
                from app.services.event_service import EventService, EventUpdate
                event_service = EventService(self.session)
                
                updated = await event_service.update_event(
                    event_id,
                    EventUpdate(
                        start_time=request.new_start_time,
                        end_time=request.new_end_time
                    ),
                    actor_id
                )
                
                if updated:
                    affected_events.append(event_id)
            
        elif action == "reschedule_conflicting":
            # Reschedule the conflicting event
            if request.new_start_time and request.new_end_time:
                from app.services.event_service import EventService, EventUpdate
                event_service = EventService(self.session)
                
                updated = await event_service.update_event(
                    conflicting_event_id,
                    EventUpdate(
                        start_time=request.new_start_time,
                        end_time=request.new_end_time
                    ),
                    actor_id
                )
                
                if updated:
                    affected_events.append(conflicting_event_id)
        
        elif action == "merge":
            # Merge events (extend primary event to include both)
            # This is complex and requires business logic
            affected_events = [event_id, conflicting_event_id]
        
        elif action == "cancel":
            # Cancel the conflicting event
            from app.services.event_service import EventService
            event_service = EventService(self.session)
            
            success = await event_service.delete_event(
                conflicting_event_id,
                actor_id
            )
            if success:
                affected_events.append(conflicting_event_id)
        
        # Update conflict status
        await self.session.execute("""
            UPDATE conflicts 
            SET status = 'resolved',
                resolved_by = :actor_id,
                resolved_at = NOW(),
                resolution_action = :action
            WHERE id = :conflict_id
        """, {
            "conflict_id": request.conflict_id,
            "actor_id": actor_id,
            "action": action
        })
        
        await self.session.commit()
        
        # Count remaining conflicts
        result = await self.session.execute("""
            SELECT COUNT(*) FROM conflicts 
            WHERE (event_id = :event_id OR conflicting_event_id = :event_id)
            AND status != 'resolved'
        """, {"event_id": event_id})
        
        remaining = result.scalar()
        
        return ConflictResolutionResponse(
            resolved=True,
            conflicts_remaining=remaining,
            action_taken=action,
            affected_events=affected_events,
            message=f"Conflict resolved via {action}"
        )
    
    async def _suggest_alternative_time(
        self,
        start_time: datetime,
        end_time: datetime,
        conflict_start: datetime,
        conflict_end: datetime,
        duration: float,
        search_hours: int = 48
    ) -> Optional[Tuple[datetime, datetime]]:
        """Suggest an alternative time slot."""
        search_start = conflict_end + timedelta(minutes=15)
        search_end = conflict_end + timedelta(hours=search_hours)
        
        # Find free slot
        query = """
            WITH RECURSIVE time_slots AS (
                SELECT :search_start::timestamptz AS slot_start,
                       :search_start::timestamptz + (:duration * interval '1 minute') AS slot_end
                UNION ALL
                SELECT slot_start + interval '30 minutes',
                       slot_end + interval '30 minutes'
                FROM time_slots
                WHERE slot_start < :search_end
            )
            SELECT ts.slot_start, ts.slot_end
            FROM time_slots ts
            WHERE NOT EXISTS (
                SELECT 1 FROM events e
                WHERE e.status = 'scheduled'
                  AND e.start_time < ts.slot_end
                  AND e.end_time > ts.slot_start
            )
            LIMIT 1
        """
        
        result = await self.session.execute(query, {
            "search_start": search_start,
            "search_end": search_end,
            "duration": duration
        })
        
        row = result.fetchone()
        if row:
            return (row.slot_start, row.slot_end)
        
        return None
    
    async def get_conflicts(
        self,
        status: Optional[ConflictStatus] = None,
        event_id: Optional[UUID] = None
    ) -> List[ConflictResponse]:
        """Get list of conflicts."""
        query = "SELECT * FROM conflicts WHERE TRUE"
        params = {}
        
        if status:
            query += " AND status = :status"
            params["status"] = status.value
        
        if event_id:
            query += " AND (event_id = :event_id OR conflicting_event_id = :event_id)"
            params["event_id"] = event_id
        
        query += " ORDER BY detected_at DESC"
        
        result = await self.session.execute(query, params)
        rows = result.fetchall()
        
        return [self._row_to_conflict_response(row) for row in rows]
    
    def _row_to_conflict_response(self, row) -> ConflictResponse:
        """Convert database row to ConflictResponse."""
        return ConflictResponse(
            id=row.id,
            event_id=row.event_id,
            conflicting_event_id=row.conflicting_event_id,
            conflict_type=row.conflict_type,
            overlap_start=row.overlap_start,
            overlap_end=row.overlap_end,
            suggested_start=row.suggested_start,
            suggested_end=row.suggested_end,
            suggested_reason=row.suggested_reason,
            status=ConflictStatus(row.status) if row.status else ConflictStatus.DETECTED,
            created_at=row.detected_at
        )


async def get_conflict_service(session: AsyncSession) -> ConflictService:
    """Create conflict service instance."""
    return ConflictService(session)
