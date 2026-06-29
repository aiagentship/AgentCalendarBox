"""
AgentCalendarBox - Notification Service
=======================================
Handle reminders and notifications.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import NotificationRequest, NotificationResponse, NotificationType


class NotificationService:
    """Service for managing notifications."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._notifiers: Dict[str, Any] = {}
    
    async def schedule_reminder(
        self,
        event_id: UUID,
        reminder_type: NotificationType,
        recipient_address: str,
        minutes_before: int,
        subject: Optional[str] = None,
        body: Optional[str] = None
    ) -> UUID:
        """Schedule a reminder for an event."""
        # Get event details
        result = await self.session.execute(
            "SELECT * FROM events WHERE id = :event_id",
            {"event_id": event_id}
        )
        event = result.fetchone()
        
        if not event:
            raise ValueError(f"Event {event_id} not found")
        
        # Calculate reminder time
        reminder_time = event.start_time - timedelta(minutes=minutes_before)
        
        # Generate subject/body if not provided
        if not subject:
            subject = f"Reminder: {event.title} in {minutes_before} minutes"
        
        if not body:
            body = f"""Event Reminder:
Title: {event.title}
Time: {event.start_time.strftime('%Y-%m-%d %H:%M')}
Location: {event.location or 'TBD'}
"""
        
        # Store notification
        result = await self.session.execute("""
            INSERT INTO notifications (
                event_id, notification_type, recipient_type, recipient_address,
                subject, body, scheduled_at, status
            ) VALUES (
                :event_id, :notification_type, :recipient_type, :recipient_address,
                :subject, :body, :scheduled_at, 'pending'
            )
            RETURNING id
        """, {
            "event_id": event_id,
            "notification_type": reminder_type.value,
            "recipient_type": reminder_type.value,
            "recipient_address": recipient_address,
            "subject": subject,
            "body": body,
            "scheduled_at": reminder_time
        })
        
        await self.session.commit()
        return result.scalar()
    
    async def create_notification(
        self,
        request: NotificationRequest
    ) -> NotificationResponse:
        """Create a notification."""
        scheduled_at = request.scheduled_at or datetime.utcnow()
        
        result = await self.session.execute("""
            INSERT INTO notifications (
                event_id, notification_type, recipient_type, recipient_address,
                subject, body, scheduled_at, status
            ) VALUES (
                :event_id, :notification_type, :recipient_type, :recipient_address,
                :subject, :body, :scheduled_at, 'pending'
            )
            RETURNING id, status
        """, {
            "event_id": request.event_id,
            "notification_type": request.notification_type.value,
            "recipient_type": request.notification_type.value,
            "recipient_address": request.recipient_address,
            "subject": request.subject,
            "body": request.body,
            "scheduled_at": scheduled_at
        })
        
        await self.session.commit()
        row = result.fetchone()
        
        return NotificationResponse(
            id=row.id,
            status=row.status,
            sent_at=None
        )
    
    async def get_pending_notifications(
        self,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get notifications ready to be sent."""
        result = await self.session.execute("""
            SELECT * FROM notifications
            WHERE status = 'pending'
              AND scheduled_at <= NOW()
            ORDER BY scheduled_at ASC
            LIMIT :limit
        """, {"limit": limit})
        
        rows = result.fetchall()
        return [self._row_to_dict(row) for row in rows]
    
    async def mark_sent(
        self,
        notification_id: UUID,
        error_message: Optional[str] = None
    ) -> None:
        """Mark notification as sent or failed."""
        status = 'failed' if error_message else 'sent'
        
        await self.session.execute("""
            UPDATE notifications
            SET status = :status,
                sent_at = CASE WHEN :status = 'sent' THEN NOW() ELSE sent_at END,
                error_message = :error_message,
                retry_count = retry_count + 1
            WHERE id = :notification_id
        """, {
            "notification_id": notification_id,
            "status": status,
            "error_message": error_message
        })
        await self.session.commit()
    
    async def cancel_notification(self, notification_id: UUID) -> bool:
        """Cancel a pending notification."""
        result = await self.session.execute("""
            UPDATE notifications
            SET status = 'cancelled'
            WHERE id = :notification_id AND status = 'pending'
            RETURNING id
        """, {"notification_id": notification_id})
        await self.session.commit()
        return result.fetchone() is not None
    
    async def get_notifications_for_event(
        self,
        event_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get all notifications for an event."""
        result = await self.session.execute("""
            SELECT * FROM notifications WHERE event_id = :event_id
            ORDER BY scheduled_at DESC
        """, {"event_id": event_id})
        
        rows = result.fetchall()
        return [self._row_to_dict(row) for row in rows]
    
    def _row_to_dict(self, row) -> Dict[str, Any]:
        """Convert database row to dictionary."""
        return {key: getattr(row, key) for key in row.keys()}


async def get_notification_service(session: AsyncSession) -> NotificationService:
    """Create notification service instance."""
    return NotificationService(session)
