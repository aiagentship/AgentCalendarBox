"""
AgentCalendarBox - Digest Service
=================================
Generate daily/weekly/monthly scheduling digests.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    DigestRequest, DigestResponse, Conflict, 
    DigestType, SourceChannel
)
from app.services.conflict_service import ConflictService


class DigestService:
    """Service for generating scheduling digests."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def generate_digest(
        self,
        request: DigestRequest
    ) -> DigestResponse:
        """Generate a scheduling digest."""
        
        # Determine time period
        now = datetime.utcnow()
        
        if request.start_date and request.end_date:
            period_start = request.start_date
            period_end = request.end_date
        elif request.digest_type == DigestType.DAILY:
            period_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            period_end = period_start + timedelta(days=1)
        elif request.digest_type == DigestType.WEEKLY:
            # Start from Monday
            days_since_monday = now.weekday()
            period_start = (now - timedelta(days=days_since_monday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            period_end = period_start + timedelta(days=7)
        elif request.digest_type == DigestType.MONTHLY:
            period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            # Calculate end of month
            if now.month == 12:
                period_end = now.replace(year=now.year + 1, month=1, day=1)
            else:
                period_end = now.replace(month=now.month + 1, day=1)
        else:
            period_start = now
            period_end = now + timedelta(days=1)
        
        # Count scheduled events
        events_result = await self.session.execute("""
            SELECT COUNT(*) FROM events
            WHERE status = 'scheduled'
              AND start_time >= :start
              AND start_time < :end
        """, {"start": period_start, "end": period_end})
        
        events_count = events_result.scalar()
        
        # Detect conflicts in period
        conflict_service = ConflictService(self.session)
        conflicts = await conflict_service.detect_conflicts(
            start_time=period_start,
            end_time=period_end
        )
        
        # Count renewals due (mock - would query from CRM integration)
        renewals_count = 0
        
        # Compile actions
        actions = []
        if conflicts:
            actions.append(f"Conflicts flagged: {len(conflicts)}")
        if events_count > 0:
            actions.append(f"Reminders sent for {events_count} events")
        
        return DigestResponse(
            events_scheduled=events_count,
            conflicts_detected=conflicts,
            renewals_due=renewals_count,
            actions=actions,
            period_start=period_start,
            period_end=period_end,
            generated_at=now
        )
    
    async def create_digest_notification(
        self,
        digest: DigestResponse,
        recipient_type: str,
        recipient_address: str
    ) -> UUID:
        """Store digest for notification."""
        result = await self.session.execute("""
            INSERT INTO digests (
                digest_type, recipient_type, recipient_address,
                data, events_count, conflicts_count, renewals_count,
                status, period_start, period_end
            ) VALUES (
                :digest_type, :recipient_type, :recipient_address,
                :data, :events_count, :conflicts_count, :renewals_count,
                'pending', :period_start, :period_end
            )
            RETURNING id
        """, {
            "digest_type": request.digest_type.value if hasattr(request, 'digest_type') else 'daily',
            "recipient_type": recipient_type,
            "recipient_address": recipient_address,
            "data": digest.model_dump(exclude={'conflicts_detected'}),
            "events_count": digest.events_scheduled,
            "conflicts_count": len(digest.conflicts_detected),
            "renewals_count": digest.renewals_due,
            "period_start": digest.period_start,
            "period_end": digest.period_end
        })
        
        await self.session.commit()
        return result.scalar()
    
    async def get_digests(
        self,
        status: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get pending digests for sending."""
        query = "SELECT * FROM digests WHERE TRUE"
        params = {}
        
        if status:
            query += " AND status = :status"
            params["status"] = status
        
        query += " ORDER BY generated_at DESC LIMIT :limit"
        params["limit"] = limit
        
        result = await self.session.execute(query, params)
        rows = result.fetchall()
        
        return [self._row_to_dict(row) for row in rows]
    
    async def mark_digest_sent(self, digest_id: UUID) -> None:
        """Mark digest as sent."""
        await self.session.execute("""
            UPDATE digests
            SET status = 'sent', sent_at = NOW()
            WHERE id = :digest_id
        """, {"digest_id": digest_id})
        await self.session.commit()
    
    def _row_to_dict(self, row) -> Dict[str, Any]:
        """Convert database row to dictionary."""
        return {key: getattr(row, key) for key in row.keys()}


async def get_digest_service(session: AsyncSession) -> DigestService:
    """Create digest service instance."""
    return DigestService(session)
