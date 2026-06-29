"""
AgentCalendarBox - Background Worker
====================================
Processes reminders, notifications, and scheduled tasks.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any

import asyncpg

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database connection settings
DATABASE_URL = "postgresql://postgres:postgres@postgres:5432/agentcalendar"
REDIS_URL = "redis://redis:6379/0"


async def process_pending_notifications():
    """Process and send pending notifications."""
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        # Get pending notifications
        rows = await conn.fetch("""
            SELECT * FROM notifications
            WHERE status = 'pending'
              AND scheduled_at <= NOW()
            ORDER BY scheduled_at ASC
            LIMIT 100
        """)
        
        for row in rows:
            notification_id = row['id']
            notification_type = row['notification_type']
            recipient = row['recipient_address']
            subject = row['subject']
            body = row['body']
            event_id = row['event_id']
            
            try:
                # Send notification based on type
                if notification_type == 'email':
                    success = await send_email(recipient, subject, body)
                elif notification_type == 'slack':
                    success = await send_slack_message(recipient, subject, body)
                elif notification_type == 'teams':
                    success = await send_teams_message(recipient, subject, body)
                else:
                    logger.warning(f"Unknown notification type: {notification_type}")
                    continue
                
                if success:
                    await conn.execute(
                        """
                        UPDATE notifications
                        SET status = 'sent', sent_at = NOW()
                        WHERE id = $1
                        """,
                        notification_id
                    )
                    logger.info(f"Sent notification {notification_id} to {recipient}")
                else:
                    raise Exception("Failed to send")
                    
            except Exception as e:
                logger.error(f"Failed to send notification {notification_id}: {e}")
                await conn.execute(
                    """
                    UPDATE notifications
                    SET status = 'failed', error_message = $2, retry_count = retry_count + 1
                    WHERE id = $1
                    """,
                    notification_id,
                    str(e)
                )
                
    finally:
        await conn.close()


async def send_email(to_email: str, subject: str, body: str) -> bool:
    """Send email notification."""
    # Email sending implementation
    logger.info(f"Sending email to {to_email}: {subject}")
    
    # SMTP implementation would go here
    # For now, just log
    return True


async def send_slack_message(channel: str, subject: str, body: str) -> bool:
    """Send Slack message."""
    logger.info(f"Sending Slack message to {channel}: {subject}")
    return True


async def send_teams_message(webhook: str, subject: str, body: str) -> bool:
    """Send Teams message via webhook."""
    logger.info(f"Sending Teams message via webhook: {subject}")
    return True


async def process_digests():
    """Generate and send scheduled digests."""
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        # Get pending digests
        rows = await conn.fetch("""
            SELECT * FROM digests
            WHERE status = 'pending'
              AND generated_at <= NOW()
            ORDER BY generated_at ASC
        """)
        
        for row in rows:
            digest_id = row['id']
            digest_type = row['digest_type']
            recipient_type = row['recipient_type']
            recipient_address = row['recipient_address']
            
            try:
                # Send digest
                if recipient_type == 'slack':
                    success = await send_slack_message(
                        recipient_address,
                        "AgentCalendarBox Digest",
                        json.dumps(row['data'])
                    )
                elif recipient_type == 'email':
                    success = await send_email(
                        recipient_address,
                        f"AgentCalendarBox {digest_type.title()} Digest",
                        str(row['data'])
                    )
                else:
                    logger.warning(f"Unknown recipient type: {recipient_type}")
                    continue
                
                if success:
                    await conn.execute(
                        "UPDATE digests SET status = 'sent', sent_at = NOW() WHERE id = $1",
                        digest_id
                    )
                    logger.info(f"Sent digest {digest_id} to {recipient_address}")
                    
            except Exception as e:
                logger.error(f"Failed to send digest {digest_id}: {e}")
                
    finally:
        await conn.close()


async def check_and_schedule_reminders():
    """Check for upcoming events and schedule reminders."""
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        # Get events with reminders that haven't been scheduled yet
        rows = await conn.fetch("""
            SELECT id, title, start_time, reminders, participants
            FROM events
            WHERE status = 'scheduled'
              AND start_time > NOW()
              AND start_time < NOW() + interval '24 hours'
        """)
        
        for row in rows:
            event_id = row['id']
            reminders = json.loads(row['reminders']) if isinstance(row['reminders'], str) else row['reminders']
            participants = json.loads(row['participants']) if isinstance(row['participants'], str) else row['participants']
            
            for reminder in reminders:
                if reminder.get('sent'):
                    continue
                
                minutes_before = reminder.get('minutes_before', 15)
                reminder_time = row['start_time'] - timedelta(minutes=minutes_before)
                
                recipient = None
                for p in participants:
                    if p.get('role') == 'organizer':
                        recipient = p.get('email')
                        break
                
                # Check if notification already exists
                exists = await conn.fetchval("""
                    SELECT 1 FROM notifications
                    WHERE event_id = $1
                      AND scheduled_at = $2
                    LIMIT 1
                """, event_id, reminder_time)
                
                if not exists:
                    await conn.execute("""
                        INSERT INTO notifications (
                            event_id, notification_type, recipient_type,
                            recipient_address, subject, body, scheduled_at
                        ) VALUES ($1, 'reminder', 'email', $2, $3, $4, $5)
                    """,
                        event_id,
                        recipient or 'calendar@local',
                        f"Reminder: {row['title']} in {minutes_before} minutes",
                        f"Event: {row['title']}\nTime: {row['start_time']}",
                        reminder_time
                    )
                    logger.info(f"Scheduled reminder for event {event_id}")
                    
    finally:
        await conn.close()


async def delete_old_notifications():
    """Clean up old sent notifications."""
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        result = await conn.execute("""
            DELETE FROM notifications
            WHERE status = 'sent'
              AND sent_at < NOW() - interval '30 days'
        """)
        logger.info(f"Cleaned up old notifications: {result}")
        
    finally:
        await conn.close()


async def worker_loop():
    """Main worker loop."""
    logger.info("AgentCalendarBox Worker started")
    
    while True:
        try:
            # Process notifications
            await process_pending_notifications()
            
            # Process digests
            await process_digests()
            
            # Check for new reminders to schedule
            await check_and_schedule_reminders()
            
            # Clean up old data
            await delete_old_notifications()
            
        except Exception as e:
            logger.error(f"Worker error: {e}", exc_info=True)
        
        # Sleep for a minute
        await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(worker_loop())
